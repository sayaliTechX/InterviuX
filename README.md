# 🎤 InterviuX – AI-Powered Mock Interview Platform

InterviuX is a full-stack AI-powered mock interview platform that helps students and job seekers prepare for HR and Technical interviews through interactive AI-generated conversations, voice-based responses, and automated performance evaluation.

## 🚀 Features

* 🤖 AI-generated HR and Technical interview questions using Google Gemini AI
* 🎙️ Voice-enabled interview interaction using Web Speech API
* 📊 AI-based performance evaluation and feedback
* 👤 User authentication (Sign Up/Login)
* 📈 Dashboard for interview tracking and analytics
* 🔄 Multi-API key rotation for uninterrupted AI responses
* 📝 Fallback question bank when AI services are unavailable
* 💾 SQLite database for user and interview data management

## 🛠️ Tech Stack

### Frontend

* HTML5
* CSS3
* JavaScript
* Web Speech API

### Backend

* Python
* Flask
* Google Gemini API

### Database

* SQLite

## 📂 Project Structure

```text
InterviuX/
│
├── backend/
│   ├── app.py
│   ├── questions.json
│   └── users.db
│
├── frontend/
│   ├── Landing page/
│   ├── static/
│   └── templates/
│       ├── index.html
│       ├── login.html
│       ├── signup.html
│       ├── dashboard.html
│       ├── interview.html
│       └── analysis.html
│
├── tmp/
│   └── check_model.py
│
├── .env
├── users.db
└── README.md
```

## ⚙️ Installation & Setup

### Clone Repository

```bash
git clone https://github.com/yourusername/InterviuX.git
cd InterviuX
```

### Create Virtual Environment

```bash
python -m venv .venv
```

### Activate Virtual Environment

Windows:

```bash
.venv\Scripts\activate
```

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Configure Environment Variables

Create a `.env` file:

```env
GEMINI_API_KEY_1=YOUR_API_KEY
GEMINI_API_KEY_2=YOUR_API_KEY
GEMINI_API_KEY_3=YOUR_API_KEY
GEMINI_API_KEY_4=YOUR_API_KEY
```

### Run Application

```bash
python backend/app.py
```

Open:

```text
http://127.0.0.1:5000
```

## 🎯 Key Highlights

* AI-powered mock interview simulation
* Voice interaction support
* Automated interview evaluation
* Role-specific interview preparation
* Real-time AI-generated feedback
* Secure authentication system

## 📸 Screenshots

* Landing Page
  
  <img width="1868" height="872" alt="image" src="https://github.com/user-attachments/assets/2c0d7d35-84ea-4c22-8197-23565be2e1b2" />


* Login Page
  
  <img width="1218" height="715" alt="image" src="https://github.com/user-attachments/assets/84f41411-527c-445a-a6e7-9f265d2d8560" />
  
  <img width="890" height="588" alt="image" src="https://github.com/user-attachments/assets/e7e9d845-5a9c-4c8f-b65a-93ac1249be95" />


* Dashboard
  
  <img width="1863" height="898" alt="image" src="https://github.com/user-attachments/assets/0ef379d4-6c50-468a-b3ba-375fd0939490" />

   <img width="1459" height="636" alt="image" src="https://github.com/user-attachments/assets/15d0a43c-6969-46ad-aa87-10221a225228" />


* Interview Screen
  
  <img width="1902" height="885" alt="image" src="https://github.com/user-attachments/assets/be2a645d-3b06-4c31-b442-75dd2d6f7d40" />

  <img width="1821" height="895" alt="image" src="https://github.com/user-attachments/assets/3f2fe394-fc0f-4e9b-9d85-51c74f49e022" />


* Analysis Report

  <img width="1877" height="896" alt="image" src="https://github.com/user-attachments/assets/18770f40-d864-4820-8e76-e1b0e4d108cc" />

## 👩‍💻 Author

**Sayali Mangale**

B.Tech Computer Science & Engineering 


