from fastapi import FastAPI

app = FastAPI(title="Employee Attendance System")

@app.get("/")
def health():
    return {"status": "running"}

