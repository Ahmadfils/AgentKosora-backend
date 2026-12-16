"""Aggregate v1 API router."""

from fastapi import APIRouter

from app.api.routes import auth, corrections, exams, grades, scans, students

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(scans.router)
api_router.include_router(exams.router)
api_router.include_router(corrections.router)
api_router.include_router(students.router)
api_router.include_router(grades.router)
