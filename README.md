# SocialPostAutomation

A web-based application for automating social media posts with scheduling capabilities, focusing on LinkedIn integration.

## 📋 Overview

SocialPostAutomation is a Flask-based application that allows users to schedule and automate social media posts, particularly for LinkedIn. The application provides a user-friendly interface for managing posts, scheduling them for future publication, and handling media uploads.

## ✨ Features

- **LinkedIn Integration**: Direct posting to LinkedIn through API integration
- **Post Scheduling**: Schedule posts for future publication
- **Media Upload Support**: Upload and attach images/media to your posts
- **Database Management**: SQLite-based storage for posts and schedules
- **Web Interface**: User-friendly web UI for managing posts
- **Automated Publishing**: Background scheduler for automatic post publishing

## 🚀 Getting Started

### Prerequisites

- Python 3.7 or higher
- pip (Python package installer)
- LinkedIn API credentials (Client ID, Client Secret)

### Installation

1. Clone the repository:
```bash
git clone https://github.com/MaryamSameen/SocialPostAutomation.git
cd SocialPostAutomation
```

2. Install required dependencies:
```bash
pip install -r requirements.txt
```

3. Initialize the database:
```bash
python init_db.py
```

4. Set up environment variables for LinkedIn API:
```bash
export LINKEDIN_CLIENT_ID='your_client_id'
export LINKEDIN_CLIENT_SECRET='your_client_secret'
export LINKEDIN_REDIRECT_URI='your_redirect_uri'
```

### Running the Application

Start the Flask application:
```bash
python app.py
```

The application will be available at `http://localhost:5000`

## 📁 Project Structure

```
SocialPostAutomation/
│
├── app.py                    # Main Flask application
├── linkedin_api.py           # LinkedIn API integration
├── scheduler.py              # Post scheduling logic
├── models.py                 # Database models
├── init_db.py               # Database initialization script
├── test_media_upload.py     # Media upload testing utilities
├── templates/               # HTML templates
└── .gitignore              # Git ignore configuration
```

## 🔧 Configuration

### LinkedIn API Setup

1. Create a LinkedIn App at [LinkedIn Developers](https://www.linkedin.com/developers/)
2. Obtain your Client ID and Client Secret
3. Set the redirect URI in your app settings
4. Update the environment variables with your credentials

### Database

The application uses SQLite by default. The database is automatically created when running `init_db.py`.

## 📝 Usage

1. **Authenticate with LinkedIn**: Connect your LinkedIn account through the OAuth flow
2. **Create Posts**: Write your post content and optionally attach media
3. **Schedule Posts**: Set a date and time for automatic publication
4. **Manage Posts**: View, edit, or delete scheduled posts
5. **Monitor**: The scheduler runs in the background and publishes posts at scheduled times

## 🧪 Testing

Run media upload tests:
```bash
python test_media_upload.py
```

## 🛠️ Technologies Used

- **Flask**: Web framework
- **SQLAlchemy**: Database ORM
- **APScheduler**: Background job scheduling
- **LinkedIn API**: Social media integration
- **SQLite**: Database storage

## 📄 License

This project is open source and available under the [MIT License](LICENSE).

## 👤 Author

**Maryam Sameen**
- GitHub: [@MaryamSameen](https://github.com/MaryamSameen)

## 🤝 Contributing

Contributions, issues, and feature requests are welcome! Feel free to check the [issues page](https://github.com/MaryamSameen/SocialPostAutomation/issues).

## ⚠️ Disclaimer

This application is for educational and personal use. Please ensure you comply with LinkedIn's Terms of Service and API usage policies when using this tool.

## 📞 Support

If you have any questions or need help, please open an issue in the GitHub repository.

---

**Note**: Make sure to never commit your API credentials or sensitive information to the repository. Use environment variables or a `.env` file (excluded in `.gitignore`).
