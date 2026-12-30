# MedCareerLink (Phase 1)

## Run (Ubuntu 24.04, in the project folder)
    sudo apt install python3-venv mysql-server
    sudo mysql
      CREATE DATABASE medcareerlink CHARACTER SET utf8mb4;
      CREATE USER 'medcareer'@'localhost' IDENTIFIED BY 'choose-a-password';
      GRANT ALL ON medcareerlink.* TO 'medcareer'@'localhost';
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env      # edit it; for local http set SESSION_COOKIE_SECURE=0
    flask --app wsgi db upgrade
    flask --app wsgi seed
    python run.py             # http://127.0.0.1:5000
    python -m pytest

## Social login
Add these redirect URIs in the Google and Facebook developer consoles:
    https://medcareerlink.com/auth/google/callback
    https://medcareerlink.com/auth/facebook/callback
For local testing use http://localhost:5000 and open the site at that address.

## Accounts
Admin: run `flask --app wsgi create-admin`, then open /admin/login.
Employers must be approved by the admin before they can post jobs.
Resumes are saved in instance/resumes. On hosting with temporary disks, set RESUME_DIR to a persistent disk.

## Payment
Set RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET and JOB_FEE_PAISE in .env. Use test keys (rzp_test_) first. Without keys, jobs publish free.

## Not done yet
Legal review of Privacy and Terms, education and experience history.
