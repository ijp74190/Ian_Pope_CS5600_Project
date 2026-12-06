# Ian_Pope_CS5600_Project
Ian Pope 700717419
A repository for my CS 5600 Advanced Database systems project for the Fall of 2026. The project is the creation of a mock EMR (electronic medical record system) that relies on Python, Flask, and Postgres.

[QUERIES.md](QUERIES.md) explains every query the application can run, where it is in the code and how it works.

## Setup (Windows PowerShell)

1. Install the dependencies:

   ```powershell
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Create the database and load the tables, rules and sample data. If you already have the tables, see below instead.

   ```powershell
   $pg = "C:\Program Files\PostgreSQL\18\bin"
   & "$pg\createdb.exe" -U postgres emr
   & "$pg\psql.exe" -U postgres -d emr -v ON_ERROR_STOP=1 -f database\emr_tables.sql -f database\emr_constraints.sql -f database\emr_indexes.sql -f database\sample_data.sql
   ```

   To add the rules to existing tables, run this with your database's name after `-d`, and use the same name in step 3. Run it only once: it fails if the rules already exist, or if existing rows break them.

   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -d postgres -v ON_ERROR_STOP=1 -f database\emr_constraints.sql -f database\emr_indexes.sql
   ```

3. Copy `.env.example` to `.env` and set your Postgres password:

   ```powershell
   Copy-Item .env.example .env
   ```

4. Optional: add a larger set of demo data (about 85 people, 200 encounters, 280 accounts and
   1,000 transactions). Each run adds another full set, so run it once.

   ```powershell
   python database\demo_data.py
   ```

5. Run the app and open http://127.0.0.1:5000

   ```powershell
   python app.py
   ```
