import os
import pytz
import logging
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR
from models import db, Post
from linkedin_api import post_to_linkedin  # Updated import
from dotenv import load_dotenv

load_dotenv()

# Configure logging to file and console
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("scheduler.log"),
        logging.StreamHandler()  # Also log to console
    ]
)

scheduler = BackgroundScheduler()

def run_post_job(post_id, app):
    """Runs a scheduled LinkedIn post job."""
    with app.app_context():
        try:
            post = Post.query.get(post_id)
            if not post:
                logging.error(f"[Scheduler] Post ID {post_id} not found.")
                return
            
            # Check if post is already posted
            if post.status == "posted":
                logging.info(f"[Scheduler] Post {post_id} already posted, skipping.")
                return
            
            # Get org_id from environment variable
            org_id = os.getenv('LINKEDIN_ORG_ID')
            if not org_id:
                logging.error(f"[Scheduler] LINKEDIN_ORG_ID not set in environment")
                post.status = "failed"
                post.error_message = "LINKEDIN_ORG_ID not configured"
                db.session.commit()
                return
            
            org_urn = f"urn:li:organization:{org_id}"
            
            # Log media info if present
            if post.media_path:
                logging.info(f"[Scheduler] Post {post_id} includes media: {post.media_path}")
            
            logging.info(f"[Scheduler] Running job for post {post_id} to org {org_urn}")
            
            # Update status to posting
            post.status = "posting"
            db.session.commit()
            
            # Post to LinkedIn (with or without media)
            result = post_to_linkedin(post, org_urn)
            
            # Update status to posted
            post.status = "posted"
            post.linkedin_post_urn = result.get('id', '')
            db.session.commit()
            
            logging.info(f"[Scheduler] Successfully posted {post_id} → LinkedIn ID: {result.get('id')}")
            print(f"[Scheduler] SUCCESS: Posted {post_id} → LinkedIn ID: {result.get('id')}")
            
            # Clean up uploaded media file after successful post (optional)
            # Uncomment if you want to delete media after posting
            # if post.media_path and os.path.exists(post.media_path):
            #     try:
            #         os.remove(post.media_path)
            #         logging.info(f"[Scheduler] Cleaned up media file: {post.media_path}")
            #     except Exception as e:
            #         logging.warning(f"[Scheduler] Could not delete media file: {e}")
            
        except Exception as e:
            logging.exception(f"[Scheduler] Failed to post {post_id}: {str(e)}")
            try:
                post = Post.query.get(post_id)
                if post:
                    post.status = "failed"
                    post.error_message = str(e)
                    db.session.commit()
            except:
                logging.error(f"[Scheduler] Could not update failed status for post {post_id}")

def job_listener(event):
    """Listen to job events for debugging"""
    if event.exception:
        logging.error(f"[Scheduler] Job crashed: {event.job_id}")
    else:
        logging.info(f"[Scheduler] Job executed successfully: {event.job_id}")

def start_scheduler(app):
    """Start the scheduler with Flask app context"""
    if not scheduler.running:
        scheduler.add_listener(job_listener, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
        scheduler.start()
        logging.info("[Scheduler] Started")
        
        # Reschedule existing posts on startup
        with app.app_context():
            reschedule_existing_posts(app)
    else:
        logging.info("[Scheduler] Already running")

def reschedule_existing_posts(app):
    """Reschedule posts that should be scheduled but aren't running"""
    try:
        scheduled_posts = Post.query.filter_by(status='scheduled').all()
        current_time = datetime.utcnow()
        
        for post in scheduled_posts:
            if post.scheduled_at:
                if post.scheduled_at > current_time:
                    # Future post - reschedule it
                    schedule_post_job(post.id, post.scheduled_at, app)
                    logging.info(f"[Scheduler] Rescheduled existing post {post.id}")
                else:
                    # Past post that wasn't sent - run it now
                    logging.warning(f"[Scheduler] Found past scheduled post {post.id}, running now")
                    run_post_job(post.id, app)
    except Exception as e:
        logging.error(f"[Scheduler] Error rescheduling existing posts: {e}")

def schedule_post_job(post_id, scheduled_time, app=None):
    """Schedule a post job"""
    try:
        # Get app from current context if not provided
        if app is None:
            from flask import current_app
            app = current_app._get_current_object()
        
        tz = pytz.timezone("Asia/Karachi")
        
        # Convert to timezone-aware datetime if needed
        if scheduled_time.tzinfo is None:
            scheduled_time = tz.localize(scheduled_time)
        else:
            scheduled_time = scheduled_time.astimezone(tz)
        
        job_id = f"post_job_{post_id}"
        
        # Remove existing job if any
        existing_job = scheduler.get_job(job_id)
        if existing_job:
            scheduler.remove_job(job_id)
            logging.info(f"[Scheduler] Removed existing job: {job_id}")
        
        # Add new job
        scheduler.add_job(
            func=run_post_job,
            trigger="date",
            run_date=scheduled_time,
            args=[post_id, app],  # Pass app as argument
            id=job_id,
            replace_existing=True,
            misfire_grace_time=3600  # Allow 1 hour grace period for missed jobs
        )
        
        logging.info(f"[Scheduler] Job scheduled: {job_id} at {scheduled_time}")
        print(f"[Scheduler] Job scheduled: {job_id} at {scheduled_time}")
        
        # List all jobs for debugging
        jobs = scheduler.get_jobs()
        logging.info(f"[Scheduler] Total active jobs: {len(jobs)}")
        for job in jobs:
            logging.info(f"  - {job.id}: {job.next_run_time}")
            
    except Exception as e:
        logging.error(f"[Scheduler] Error scheduling job for post {post_id}: {e}")
        raise

def remove_post_job(post_id):
    """Remove a scheduled job"""
    try:
        job_id = f"post_job_{post_id}"
        if scheduler.get_job(job_id):
            scheduler.remove_job(job_id)
            logging.info(f"[Scheduler] Removed job: {job_id}")
            return True
        return False
    except Exception as e:
        logging.error(f"[Scheduler] Error removing job for post {post_id}: {e}")
        return False

def shutdown_scheduler():
    """Gracefully shutdown the scheduler"""
    if scheduler.running:
        scheduler.shutdown()
        logging.info("[Scheduler] Shutdown complete")