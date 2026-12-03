# Setup

1. Create and activate `.venv`.
2. Copy `backend/.env.example` to `backend/.env` and configure PostgreSQL.
3. Install: `pip install -r requirements.txt`.
4. Run migrations: `python backend/manage.py migrate`.
5. Bootstrap the first Administrator:
   `python backend/manage.py create_first_administrator --phone +2547... --name "Administrator" --password 'Strong unique 12+ password'`

The backend never starts a server through this setup guide.
