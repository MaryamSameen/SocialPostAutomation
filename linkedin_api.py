import os, json
from flask import Blueprint, redirect, request, session, current_app
from requests_oauthlib import OAuth2Session
import requests
from models import db, Token
from dotenv import load_dotenv
import time
import mimetypes

# Load .env before reading any variables
load_dotenv()

linkedin_bp = Blueprint('linkedin', __name__)

# ENV variables
CLIENT_ID = os.getenv("LINKEDIN_CLIENT_ID")
CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET")
REDIRECT_URI = os.getenv("LINKEDIN_REDIRECT_URI")

# Scopes needed for posting to company pages only
scope = ["rw_organization_admin", "w_organization_social"]

AUTH_URL = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"

# ---------- TOKEN STORAGE ----------
def store_token(token_dict):
    """Store token JSON in DB (overwrite existing for provider='linkedin')."""
    tok = Token.query.filter_by(provider="linkedin").first()
    token_json = json.dumps(token_dict)
    if tok:
        tok.token_json = token_json
    else:
        tok = Token(provider="linkedin", token_json=token_json)
        db.session.add(tok)
    db.session.commit()

def get_stored_token():
    tok = Token.query.filter_by(provider="linkedin").first()
    return tok.get_token() if tok else None

# ---------- AUTH ROUTES ----------
@linkedin_bp.route("/auth/linkedin")
def auth_linkedin():
    if not CLIENT_ID or not CLIENT_SECRET or not REDIRECT_URI:
        return "LINKEDIN_CLIENT_ID/SECRET/REDIRECT_URI must be set in .env", 500
    linkedin = OAuth2Session(CLIENT_ID, redirect_uri=REDIRECT_URI, scope=scope)
    url, state = linkedin.authorization_url(AUTH_URL)
    session['oauth_state'] = state
    return redirect(url)

@linkedin_bp.route("/callback/linkedin")
def callback_linkedin():
    linkedin = OAuth2Session(CLIENT_ID, redirect_uri=REDIRECT_URI, state=session.get('oauth_state'))
    token = linkedin.fetch_token(
        TOKEN_URL,
        client_secret=CLIENT_SECRET,
        client_id=CLIENT_ID,              # explicitly pass client ID
        include_client_id=True,           # ensure client_id is included in body
        authorization_response=request.url
    )
    # Store token in DB
    store_token(token)

    # Try to fetch admin organizations
    try:
        orgs = discover_admin_organizations(token)
        session['linkedin_orgs'] = orgs
        return f"""
        <h2>LinkedIn Connected Successfully ✅</h2>
        <p>Your organization URNs (use in .env as LINKEDIN_ORG_ID):</p>
        <ul>
            {''.join(f'<li>{o}</li>' for o in orgs)}
        </ul>
        <p><b>Example:</b> If URN is <code>urn:li:organization:12345678</code>, your Org ID is <code>12345678</code>.</p>
        <p>You can now close this tab and return to the app.</p>
        """
    except Exception as e:
        current_app.logger.exception("Failed to discover orgs: %s", e)
        return "LinkedIn connected, but failed to fetch organizations. Check logs."

# ---------- API HELPERS ----------
def discover_admin_organizations(token):
    """Return list of organization URNs the user is admin of."""
    access_token = token.get('access_token')
    url = "https://api.linkedin.com/v2/organizationAcls?q=roleAssignee&role=ADMINISTRATOR&state=APPROVED"
    headers = {"Authorization": f"Bearer {access_token}"}
    r = requests.get(url, headers=headers)
    r.raise_for_status()
    data = r.json()
    org_urns = []
    for el in data.get("elements", []):
        org = el.get("organization")
        if org:
            org_urns.append(org)  # format: urn:li:organization:12345
    return org_urns

def register_image_upload(org_urn):
    """Register an image upload with LinkedIn and get upload URL"""
    token = get_stored_token()
    if not token:
        raise RuntimeError("No LinkedIn token stored")
    
    access_token = token.get('access_token')
    url = "https://api.linkedin.com/v2/assets?action=registerUpload"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "registerUploadRequest": {
            "recipes": ["urn:li:digitalmediaRecipe:feedshare-image"],
            "owner": org_urn,
            "serviceRelationships": [
                {
                    "relationshipType": "OWNER",
                    "identifier": "urn:li:userGeneratedContent"
                }
            ]
        }
    }
    
    current_app.logger.info(f"Registering upload with payload: {json.dumps(payload, indent=2)}")
    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    result = resp.json()
    current_app.logger.info(f"Registration response: {json.dumps(result, indent=2)}")
    return result

def upload_image_to_linkedin(upload_url, file_path):
    """Upload the actual image file to LinkedIn's servers"""
    current_app.logger.info(f"Uploading file: {file_path}")
    
    # Check file exists and get info
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Media file not found: {file_path}")
    
    file_size = os.path.getsize(file_path)
    current_app.logger.info(f"File size: {file_size} bytes ({file_size / 1024:.2f} KB)")
    
    mime_type = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
    current_app.logger.info(f"MIME type: {mime_type}")
    
    try:
        with open(file_path, 'rb') as f:
            headers = {"Content-Type": mime_type}
            current_app.logger.info(f"Starting upload to: {upload_url}")
            
            # Upload with extended timeout
            resp = requests.post(upload_url, headers=headers, data=f, timeout=180)
            current_app.logger.info(f"Upload response status: {resp.status_code}")
            current_app.logger.info(f"Upload response headers: {dict(resp.headers)}")
            
            resp.raise_for_status()
            current_app.logger.info("File uploaded successfully to LinkedIn")
            return True
            
    except requests.exceptions.Timeout:
        current_app.logger.error("Upload timed out after 180 seconds")
        raise Exception("File upload timed out. LinkedIn servers may be slow.")
    except requests.exceptions.RequestException as e:
        current_app.logger.error(f"Upload request failed: {e}")
        raise Exception(f"File upload failed: {str(e)}")

def check_upload_status_improved(asset_urn, max_wait_time=15):
    """Improved upload status check - accepts both ALLOWED and AVAILABLE"""
    token = get_stored_token()
    if not token:
        raise RuntimeError("No LinkedIn token stored")
    
    access_token = token.get('access_token')
    asset_id = asset_urn.split(":")[-1]
    url = f"https://api.linkedin.com/v2/assets/{asset_id}"
    headers = {"Authorization": f"Bearer {access_token}"}
    
    start_time = time.time()
    attempt = 0
    
    while time.time() - start_time < max_wait_time:
        attempt += 1
        try:
            current_app.logger.info(f"Status check attempt {attempt}")
            resp = requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            
            status = data.get("status", "UNKNOWN")
            current_app.logger.info(f"Status: {status}")
            
            # Accept both AVAILABLE and ALLOWED as ready states
            if status in ["AVAILABLE", "ALLOWED"]:
                current_app.logger.info(f"Media ready with status: {status}")
                return True
            elif status == "FAILED":
                error_details = data.get("statusDetails", {})
                raise Exception(f"Media processing failed: {error_details}")
            
            # Wait before next check
            time.sleep(2)
            
        except requests.exceptions.RequestException as e:
            current_app.logger.warning(f"Status check failed: {e}")
            time.sleep(2)
    
    # Even if status check times out, the upload might still be usable
    current_app.logger.info(f"Status check timed out after {max_wait_time} seconds, but will try to post anyway")
    return True  # Return True to attempt posting

def post_ugc_with_media(post, org_urn, media_urn):
    """Post UGC with media (image) to LinkedIn"""
    token = get_stored_token()
    if not token:
        raise RuntimeError("No LinkedIn token stored")
    
    access_token = token.get('access_token')
    url = "https://api.linkedin.com/v2/ugcPosts"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json"
    }
    
    text = post.content
    if post.hashtags:
        text = f"{text}\n{post.hashtags}"
    
    payload = {
        "author": org_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": text},
                "shareMediaCategory": "IMAGE",
                "media": [
                    {
                        "status": "READY",
                        "description": {"text": "Image"},
                        "media": media_urn,
                        "title": {"text": "Image"}
                    }
                ]
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"}
    }
    
    current_app.logger.info(f"Posting with media payload: {json.dumps(payload, indent=2)}")
    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    current_app.logger.info(f"Post response status: {resp.status_code}")
    
    if not resp.ok:
        current_app.logger.error(f"Post failed: {resp.text}")
    
    resp.raise_for_status()
    result = resp.json()
    current_app.logger.info(f"Post successful: {result}")
    return result

def post_ugc_text(post, org_urn):
    """Post text-only UGC post to a LinkedIn organization."""
    token = get_stored_token()
    if not token:
        raise RuntimeError("No LinkedIn token stored. Authenticate first.")
    access_token = token.get('access_token')
    url = "https://api.linkedin.com/v2/ugcPosts"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json"
    }
    text = post.content
    if post.hashtags:
        text = f"{text}\n{post.hashtags}"
    payload = {
        "author": org_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": text},
                "shareMediaCategory": "NONE"
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"}
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    return resp.json()

def post_to_linkedin(post, org_urn):
    """Main function to post to LinkedIn with improved media handling"""
    try:
        if post.media_path and os.path.exists(post.media_path):
            current_app.logger.info(f"Attempting to post with media for post {post.id}")
            
            try:
                # Step 1: Register upload
                current_app.logger.info("=== STEP 1: Register Upload ===")
                register_response = register_image_upload(org_urn)
                upload_url = register_response['value']['uploadMechanism']['com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest']['uploadUrl']
                asset_urn = register_response['value']['asset']
                
                # Step 2: Upload file
                current_app.logger.info("=== STEP 2: Upload File ===")
                upload_image_to_linkedin(upload_url, post.media_path)
                
                # Step 3: Quick status check (but don't fail if it times out)
                current_app.logger.info("=== STEP 3: Check Status (Quick) ===")
                check_upload_status_improved(asset_urn, max_wait_time=10)  # Shorter wait
                
                # Step 4: Attempt to post with media
                current_app.logger.info("=== STEP 4: Create Post with Media ===")
                post.media_upload_urn = asset_urn
                db.session.commit()
                return post_ugc_with_media(post, org_urn, asset_urn)
                        
            except Exception as media_error:
                current_app.logger.error(f"Media upload process failed: {media_error}")
                # Don't automatically fallback - let user choose
                raise Exception(f"Media upload failed: {str(media_error)}. You can try posting without media using the 'Post Text Only' button.")
                
        else:
            # Text-only post
            current_app.logger.info(f"Posting text-only for post {post.id}")
            return post_ugc_text(post, org_urn)
            
    except Exception as e:
        current_app.logger.error(f"Final error in post_to_linkedin: {str(e)}")
        raise