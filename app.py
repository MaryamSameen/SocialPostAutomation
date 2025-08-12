# app.py
import os
from flask import Flask, render_template, request, redirect, url_for, flash
from dotenv import load_dotenv
from models import db, Post
from scheduler import start_scheduler, schedule_post_job, remove_post_job, scheduler
from linkedin_api import linkedin_bp, get_stored_token, discover_admin_organizations
from datetime import datetime
import logging
from werkzeug.utils import secure_filename

load_dotenv()

# Configuration for file uploads
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'mp4', 'mov'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def create_app():
    app = Flask(__name__)
    app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev")
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv("DATABASE_URL", "sqlite:///database.db")
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
    app.config['MAX_CONTENT_LENGTH'] = MAX_FILE_SIZE

    # Create upload folder if it doesn't exist
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

    # logging
    logging.basicConfig(level=logging.INFO, filename="socialpost.log", format="%(asctime)s %(levelname)s %(message)s")

    db.init_app(app)
    app.register_blueprint(linkedin_bp)

    with app.app_context():
        db.create_all()

    # start scheduler and re-schedule pending
    start_scheduler(app)

    @app.route("/")
    def index():
        posts = Post.query.order_by(Post.scheduled_at.desc()).all()
        token = None
        tok = None
        from models import Token
        tok = Token.query.filter_by(provider="linkedin").first()
        if tok:
            import json
            token = json.loads(tok.token_json)
        
        # Add debug info
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        scheduler_running = scheduler.running if scheduler else False
        org_id = os.getenv('LINKEDIN_ORG_ID')
        
        return render_template("index.html", 
                             posts=posts, 
                             token=token,
                             current_time=current_time,
                             scheduler_running=scheduler_running,
                             org_id=org_id)

    @app.route("/create", methods=["GET", "POST"])
    def create_post():
        if request.method == "POST":
            content = request.form.get("content","").strip()
            hashtags = request.form.get("hashtags","").strip()
            scheduled_at_str = request.form.get("scheduled_at")
            
            if not content:
                flash("Content is required", "danger")
                return redirect(url_for("create_post"))
            if not scheduled_at_str:
                flash("Scheduled time required", "danger")
                return redirect(url_for("create_post"))
            
            # Convert datetime
            try:
                scheduled_at = datetime.fromisoformat(scheduled_at_str)
            except Exception:
                flash("Invalid scheduled time format", "danger")
                return redirect(url_for("create_post"))
            
            # Handle file upload
            media_path = None
            media_type = None
            if 'media' in request.files:
                file = request.files['media']
                if file and file.filename and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    # Add timestamp to filename to avoid conflicts
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    filename = f"{timestamp}_{filename}"
                    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(filepath)
                    media_path = filepath
                    # Determine media type
                    ext = filename.rsplit('.', 1)[1].lower()
                    media_type = 'video' if ext in ['mp4', 'mov'] else 'image'
                    flash(f"Media file uploaded: {filename}", "info")

            p = Post(
                content=content, 
                hashtags=hashtags, 
                scheduled_at=scheduled_at, 
                platform="linkedin", 
                status="scheduled",
                media_path=media_path,
                media_type=media_type
            )
            db.session.add(p)
            db.session.commit()
            
            # Schedule the job
            schedule_post_job(p.id, p.scheduled_at, app)
            flash("Post scheduled successfully!", "success")
            return redirect(url_for("index"))
        
        return render_template("create_post.html")

    @app.route("/posts/<int:post_id>/reschedule", methods=["GET", "POST"])
    def reschedule(post_id):
        p = Post.query.get_or_404(post_id)
        
        if request.method == "POST":
            # Handle the reschedule form submission
            new_time_str = request.form.get("scheduled_at")
            if new_time_str:
                try:
                    new_time = datetime.fromisoformat(new_time_str)
                    p.scheduled_at = new_time
                    p.status = "scheduled"  # Reset status if it was failed
                    db.session.commit()
                    schedule_post_job(p.id, p.scheduled_at, app)
                    flash("Post rescheduled successfully", "success")
                except Exception as e:
                    flash(f"Error rescheduling: {str(e)}", "danger")
            return redirect(url_for("index"))
        
        # GET request - show reschedule form
        return render_template("reschedule.html", post=p)

    @app.route("/posts/<int:post_id>/delete")
    def delete_post(post_id):
        p = Post.query.get_or_404(post_id)
        
        # Remove scheduled job if exists
        job_id = f"post_job_{post_id}"
        try:
            if scheduler.get_job(job_id):
                scheduler.remove_job(job_id)
                logging.info(f"Removed scheduled job for post {post_id}")
        except Exception as e:
            logging.error(f"Error removing job: {e}")
        
        # Delete media file if exists
        if p.media_path and os.path.exists(p.media_path):
            try:
                os.remove(p.media_path)
                logging.info(f"Deleted media file: {p.media_path}")
            except Exception as e:
                logging.error(f"Error deleting media file: {e}")
        
        db.session.delete(p)
        db.session.commit()
        flash("Post deleted", "info")
        return redirect(url_for("index"))

    @app.route("/posts/<int:post_id>/post_now")
    def post_now(post_id):
        """Immediately post a scheduled post"""
        from scheduler import run_post_job
        p = Post.query.get_or_404(post_id)
        
        # Remove any existing scheduled job
        job_id = f"post_job_{post_id}"
        try:
            if scheduler.get_job(job_id):
                scheduler.remove_job(job_id)
        except:
            pass
        
        # Run the post job immediately
        try:
            run_post_job(post_id, app)
            flash("Post published successfully!", "success")
        except Exception as e:
            flash(f"Error posting: {str(e)}", "danger")
            logging.error(f"Error in post_now: {e}")
        
        return redirect(url_for("index"))

    @app.route("/posts/<int:post_id>/post_text_only")
    def post_text_only(post_id):
        """Post without media as a workaround for media upload issues"""
        from scheduler import run_post_job
        from models import Post
        
        p = Post.query.get_or_404(post_id)
        
        # Temporarily remove media info
        original_media_path = p.media_path
        original_media_type = p.media_type
        p.media_path = None
        p.media_type = None
        db.session.commit()
        
        # Remove any existing scheduled job
        job_id = f"post_job_{post_id}"
        try:
            if scheduler.get_job(job_id):
                scheduler.remove_job(job_id)
        except:
            pass
        
        # Run the post job immediately (text-only)
        try:
            run_post_job(post_id, app)
            flash("Post published successfully as text-only!", "success")
        except Exception as e:
            # Restore media info if posting failed
            p.media_path = original_media_path
            p.media_type = original_media_type
            db.session.commit()
            flash(f"Error posting: {str(e)}", "danger")
            logging.error(f"Error in post_text_only: {e}")
        
        return redirect(url_for("index"))

    return app

if __name__ == "__main__":
    app = create_app()
    app.run(debug=True)