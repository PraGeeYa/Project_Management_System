from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.supervisor.auth import router as auth_router
from app.supervisor.contact import router as contact_router
from app.supervisor.lecturer_routes import router as lecturer_router
from app.supervisor.routes import router as supervisor_router
from app.supervisor.student_routes import router as student_router

app = FastAPI(
    title="Research PMS ML Service",
    description="Machine Learning service for the Intelligent Project Management System",
    version="1.0.0"
)

# Let the React development server call this service
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(supervisor_router)
app.include_router(student_router)
app.include_router(lecturer_router)
app.include_router(contact_router)


@app.get("/")
def root():
    return {
        "message": "Research PMS ML Service is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }