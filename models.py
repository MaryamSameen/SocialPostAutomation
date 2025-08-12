# models.py
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import json

db = SQLAlchemy()

class Post(db.Model):
    __tablename__ = "posts"
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    hashtags = db.Column(db.String, nullable=True)
    media_path = db.Column(db.String, nullable=True)   # Path to uploaded media file
    media_type = db.Column(db.String, nullable=True)   # 'image' or 'video'
    media_upload_urn = db.Column(db.String, nullable=True)  # LinkedIn's media URN after upload
    scheduled_at = db.Column(db.DateTime, nullable=False)
    platform = db.Column(db.String, nullable=False, default="linkedin")  # 'linkedin' for now
    status = db.Column(db.String, default="scheduled") # scheduled / posting / posted / failed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    linkedin_post_urn = db.Column(db.String, nullable=True)
    error_message = db.Column(db.Text, nullable=True)

class Token(db.Model):
    __tablename__ = "tokens"
    id = db.Column(db.Integer, primary_key=True)
    provider = db.Column(db.String, nullable=False)  # 'linkedin'
    token_json = db.Column(db.Text, nullable=False)  # token dict as JSON string
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def get_token(self):
        return json.loads(self.token_json)