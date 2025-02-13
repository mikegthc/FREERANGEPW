from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.orm import Session
from app.core.db.database import get_db
from app.models.project import Project
from ....schemas.project import ProjectCreate, ProjectOut, ProjectUpdate

router = APIRouter(prefix="/seo", tags=["Projects"])

@router.get("/projects", response_model=List[ProjectOut])
def get_projects(db: Session = Depends(get_db)):
    projects = db.query(Project).filter(Project.is_deleted == False).all()
    return projects

@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
    new_project = Project(tenant_id=project.tenant_id, name=project.name, description=project.description)
    db.add(new_project)
    db.commit()
    db.refresh(new_project)
    return new_project

@router.put("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, project: ProjectUpdate, db: Session = Depends(get_db)):
    db_project = db.query(Project).filter(Project.id == project_id, Project.is_deleted == False).first()
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.name is not None:
        db_project.name = project.name
    if project.description is not None:
        db_project.description = project.description
    db.commit()
    db.refresh(db_project)
    return db_project

@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    db_project = db.query(Project).filter(Project.id == project_id, Project.is_deleted == False).first()
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")
    db_project.is_deleted = True
    db.commit()
    return
