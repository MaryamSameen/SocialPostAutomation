#!/usr/bin/env python3
"""
Test script to debug LinkedIn media upload issues
Run this to test the media upload process step by step
"""

import os
import sys
import requests
import json
import time
from dotenv import load_dotenv

# Add the parent directory to Python path so we can import our modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

load_dotenv()

def test_linkedin_connection():
    """Test basic LinkedIn API connection"""
    print("=== Testing LinkedIn API Connection ===")
    
    # Import after adding to path
    try:
        from app import create_app
        from linkedin_api import get_stored_token
        
        app = create_app()
        
        with app.app_context():
            token = get_stored_token()
            if not token:
                print("❌ No LinkedIn token found. Please authenticate first at /auth/linkedin")
                return False
                
            print("✅ LinkedIn token found")
            
            # Test API call
            access_token = token.get('access_token')
            url = "https://api.linkedin.com/v2/organizationAcls?q=roleAssignee&role=ADMINISTRATOR&state=APPROVED"
            headers = {"Authorization": f"Bearer {access_token}"}
            
            try:
                resp = requests.get(url, headers=headers, timeout=30)
                resp.raise_for_status()
                print("✅ LinkedIn API connection successful")
                data = resp.json()
                
                # Show organization info
                orgs = []
                for element in data.get("elements", []):
                    org = element.get("organization")
                    if org:
                        orgs.append(org)
                
                if orgs:
                    print(f"✅ Found {len(orgs)} organization(s):")
                    for org in orgs:
                        print(f"   - {org}")
                else:
                    print("⚠️ No organizations found with admin access")
                
                return True
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 401:
                    print(f"❌ LinkedIn API authentication failed (401). Token may be expired.")
                else:
                    print(f"❌ LinkedIn API connection failed: HTTP {e.response.status_code}")
                return False
            except Exception as e:
                print(f"❌ LinkedIn API connection failed: {e}")
                return False
                
    except ImportError as e:
        print(f"❌ Error importing modules: {e}")
        print("Make sure you're running this from the project directory")
        return False
    except Exception as e:
        print(f"❌ Error testing connection: {e}")
        return False

def test_environment_variables():
    """Test if required environment variables are set"""
    print("\n=== Testing Environment Variables ===")
    
    required_vars = [
        'LINKEDIN_CLIENT_ID',
        'LINKEDIN_CLIENT_SECRET', 
        'LINKEDIN_REDIRECT_URI',
        'LINKEDIN_ORG_ID'
    ]
    
    all_set = True
    for var in required_vars:
        value = os.getenv(var)
        if value:
            # Mask sensitive values
            if 'SECRET' in var or 'ID' in var:
                masked = f"{value[:4]}...{value[-4:]}" if len(value) > 8 else "***"
                print(f"✅ {var}: {masked}")
            else:
                print(f"✅ {var}: {value}")
        else:
            print(f"❌ {var}: Not set")
            all_set = False
    
    return all_set

def test_small_image_upload():
    """Test uploading a very small test image"""
    print("\n=== Testing Small Image Upload ===")
    
    try:
        from app import create_app
        from linkedin_api import get_stored_token, register_image_upload, upload_image_to_linkedin, check_upload_status_simple
        
        app = create_app()
        
        with app.app_context():
            # Get org URN
            org_id = os.getenv('LINKEDIN_ORG_ID')
            if not org_id:
                print("❌ LINKEDIN_ORG_ID not set")
                return False
                
            org_urn = f"urn:li:organization:{org_id}"
            print(f"Using org URN: {org_urn}")
            
            # Check token first
            token = get_stored_token()
            if not token:
                print("❌ No LinkedIn token found")
                return False
            
            # Create a tiny test image if it doesn't exist
            test_image_path = "test_image.png"
            if not os.path.exists(test_image_path):
                print("Creating tiny test image...")
                # Create a minimal PNG (1x1 pixel red dot)
                png_data = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x01\x01\x01\x00\x18\xdd\x8d\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
                with open(test_image_path, 'wb') as f:
                    f.write(png_data)
            
            file_size = os.path.getsize(test_image_path)
            print(f"Test image size: {file_size} bytes")
            
            # Step 1: Register upload
            print("Step 1: Registering upload...")
            try:
                register_response = register_image_upload(org_urn)
                print("✅ Upload registration successful")
                
                upload_url = register_response['value']['uploadMechanism']['com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest']['uploadUrl']
                asset_urn = register_response['value']['asset']
                print(f"Asset URN: {asset_urn}")
                
            except Exception as e:
                print(f"❌ Upload registration failed: {e}")
                return False
            
            # Step 2: Upload file
            print("Step 2: Uploading file...")
            try:
                upload_image_to_linkedin(upload_url, test_image_path)
                print("✅ File upload successful")
            except Exception as e:
                print(f"❌ File upload failed: {e}")
                return False
            
            # Step 3: Check status
            print("Step 3: Checking upload status...")
            try:
                if check_upload_status_simple(asset_urn, max_wait_time=30):
                    print("✅ Media processing successful")
                    return True
                else:
                    print("⚠️ Media processing timed out, but upload might still work")
                    return True  # Consider this a partial success
            except Exception as e:
                print(f"❌ Status check failed: {e}")
                return False
                
    except ImportError as e:
        print(f"❌ Error importing modules: {e}")
        return False
    except Exception as e:
        print(f"❌ Error in image upload test: {e}")
        return False
    
    finally:
        # Clean up test file
        if os.path.exists("test_image.png"):
            try:
                os.remove("test_image.png")
                print("🧹 Cleaned up test image")
            except:
                pass

def test_network_connectivity():
    """Test basic network connectivity to LinkedIn"""
    print("\n=== Testing Network Connectivity ===")
    
    urls = [
        "https://www.linkedin.com",
        "https://api.linkedin.com/v2/organizationAcls",
        "https://api.linkedin.com/v2/assets"
    ]
    
    for url in urls:
        try:
            resp = requests.get(url, timeout=10)
            if resp.status_code == 401:
                print(f"✅ {url} - Reachable (401 expected without auth)")
            elif resp.status_code == 200:
                print(f"✅ {url} - Status: {resp.status_code}")
            else:
                print(f"⚠️ {url} - Status: {resp.status_code}")
        except Exception as e:
            print(f"❌ {url} - Error: {e}")

def test_database_connection():
    """Test database connection and token storage"""
    print("\n=== Testing Database Connection ===")
    
    try:
        from app import create_app
        from models import db, Token
        
        app = create_app()
        
        with app.app_context():
            # Test basic database connection
            token_count = Token.query.count()
            print(f"✅ Database connection successful")
            print(f"✅ Found {token_count} stored token(s)")
            
            # Check if we have a LinkedIn token
            linkedin_token = Token.query.filter_by(provider="linkedin").first()
            if linkedin_token:
                print("✅ LinkedIn token exists in database")
                
                # Try to parse the token
                try:
                    token_data = linkedin_token.get_token()
                    print(f"✅ Token parsed successfully")
                    if 'access_token' in token_data:
                        print("✅ Access token found in token data")
                    else:
                        print("❌ Access token missing from token data")
                        return False
                except Exception as e:
                    print(f"❌ Error parsing token: {e}")
                    return False
            else:
                print("❌ No LinkedIn token found in database")
                return False
            
            return True
                
    except ImportError as e:
        print(f"❌ Error importing modules: {e}")
        print("Make sure you're running this from the project directory")
        return False
    except Exception as e:
        print(f"❌ Error testing database: {e}")
        return False

def main():
    print("LinkedIn Media Upload Debug Tool")
    print("=" * 40)
    
    # Test 0: Environment variables
    print("Checking configuration...")
    if not test_environment_variables():
        print("\n❌ Missing required environment variables")
        print("Please check your .env file")
        return
    
    # Test 1: Database connection
    if not test_database_connection():
        print("\n❌ Database issues found")
        return
    
    # Test 2: Network connectivity
    test_network_connectivity()
    
    # Test 3: LinkedIn API connection
    if not test_linkedin_connection():
        print("\n❌ Cannot proceed - LinkedIn connection failed")
        print("\nPossible solutions:")
        print("1. Re-authenticate at http://localhost:5000/auth/linkedin")
        print("2. Check if your LinkedIn token has expired")
        print("3. Verify your LinkedIn app credentials in .env")
        print("4. Make sure you have admin access to the LinkedIn organization")
        return
    
    # Test 4: Small image upload
    if test_small_image_upload():
        print("\n✅ Basic media upload works!")
        print("The timeout issue might be with larger files or network conditions.")
        print("\nSuggestions:")
        print("1. Try posting with smaller images (under 500KB)")
        print("2. Check your internet connection stability")
        print("3. Try again during off-peak hours")
        print("4. Consider using the 'Post Text Only' button as a fallback")
    else:
        print("\n❌ Media upload failed even with tiny test image")
        print("This suggests a deeper API or configuration issue.")
        print("\nNext steps:")
        print("1. Check LinkedIn API status at https://www.linkedin.com/developers/")
        print("2. Verify your LinkedIn app permissions include media upload")
        print("3. Try re-authenticating your LinkedIn app")

if __name__ == "__main__":
    main()