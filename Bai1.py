from datetime import datetime
from enum import Enum

from fastapi import FastAPI, Depends, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from sqlalchemy import create_engine, Column, Integer, String, Float
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.exc import SQLAlchemyError

from pydantic import BaseModel, Field

DATABASE_URL = "mysql+pymysql://root:password@localhost:3306/pet_boarding"

engine = create_engine(DATABASE_URL)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class BoardingSlot(Base):
    __tablename__ = "boarding_slots"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    slot_number = Column(String(50), unique=True, nullable=False, index=True)
    room_size = Column(String(30), nullable=False)
    price_per_day = Column(Float, nullable=False)
    status = Column(String(30), default="VACANT", nullable=False)


Base.metadata.create_all(bind=engine)


class RoomSize(str, Enum):
    SMALL = "SMALL"
    MEDIUM = "MEDIUM"
    LARGE = "LARGE"


class SlotStatus(str, Enum):
    VACANT = "VACANT"
    OCCUPIED = "OCCUPIED"


class BoardingSlotCreate(BaseModel):
    slot_number: str = Field(min_length=1)
    room_size: RoomSize
    price_per_day: float = Field(gt=0)
    status: SlotStatus = SlotStatus.VACANT


class BoardingSlotUpdate(BaseModel):
    slot_number: str | None = None
    room_size: RoomSize | None = None
    price_per_day: float | None = Field(default=None, gt=0)
    status: SlotStatus | None = None


class BoardingSlotResponse(BaseModel):
    id: int
    slot_number: str
    room_size: RoomSize
    price_per_day: float
    status: SlotStatus

    class Config:
        from_attributes = True


app = FastAPI(
    title="Pet Boarding Slots API",
    version="1.0.0"
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "statusCode": 422,
            "message": "Validation Error",
            "error": str(exc),
            "data": None,
            "path": request.url.path,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(SQLAlchemyError)
async def database_exception_handler(request: Request, exc: SQLAlchemyError):
    return JSONResponse(
        status_code=500,
        content={
            "statusCode": 500,
            "message": "Database Error",
            "error": str(exc),
            "data": None,
            "path": request.url.path,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.post("/boarding-slots")
def create_slot(
    slot: BoardingSlotCreate,
    request: Request,
    db: Session = Depends(get_db)
):
    try:

        existing_slot = db.query(BoardingSlot).filter(
            BoardingSlot.slot_number == slot.slot_number
        ).first()

        if existing_slot:
            return {
                "statusCode": 400,
                "message": "Slot number already exists",
                "error": "Bad Request",
                "data": None,
                "path": request.url.path,
                "timestamp": datetime.utcnow().isoformat()
            }

        new_slot = BoardingSlot(
            slot_number=slot.slot_number,
            room_size=slot.room_size.value,
            price_per_day=slot.price_per_day,
            status=slot.status.value
        )

        db.add(new_slot)
        db.commit()
        db.refresh(new_slot)

        return {
            "statusCode": 201,
            "message": "Create slot successfully",
            "error": None,
            "data": new_slot,
            "path": request.url.path,
            "timestamp": datetime.utcnow().isoformat()
        }

    except SQLAlchemyError as e:
        db.rollback()
        return {
            "statusCode": 500,
            "message": "Database Error",
            "error": str(e),
            "data": None,
            "path": request.url.path,
            "timestamp": datetime.utcnow().isoformat()
        }


@app.get("/boarding-slots")
def get_all_slots(
    request: Request,
    db: Session = Depends(get_db)
):

    slots = db.query(BoardingSlot).all()

    return {
        "statusCode": 200,
        "message": "Get all slots successfully",
        "error": None,
        "data": slots,
        "path": request.url.path,
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/boarding-slots/{slot_id}")
def get_slot_by_id(
    slot_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    slot = db.query(BoardingSlot).filter(
        BoardingSlot.id == slot_id
    ).first()

    if slot is None:
        return {
            "statusCode": 404,
            "message": "Slot not found",
            "error": "Not Found",
            "data": None,
            "path": request.url.path,
            "timestamp": datetime.utcnow().isoformat()
        }

    return {
        "statusCode": 200,
        "message": "Get slot successfully",
        "error": None,
        "data": slot,
        "path": request.url.path,
        "timestamp": datetime.utcnow().isoformat()
    }

@app.put("/boarding-slots/{slot_id}")
def update_slot(
    slot_id: int,
    slot_update: BoardingSlotUpdate,
    request: Request,
    db: Session = Depends(get_db)
):
    try:

        slot = db.query(BoardingSlot).filter(
            BoardingSlot.id == slot_id
        ).first()

        if slot is None:
            return {
                "statusCode": 404,
                "message": "Slot not found",
                "error": "Not Found",
                "data": None,
                "path": request.url.path,
                "timestamp": datetime.utcnow().isoformat()
            }

        if slot_update.slot_number:

            existing_slot = db.query(BoardingSlot).filter(
                BoardingSlot.slot_number == slot_update.slot_number,
                BoardingSlot.id != slot_id
            ).first()

            if existing_slot:
                return {
                    "statusCode": 400,
                    "message": "Slot number already exists",
                    "error": "Bad Request",
                    "data": None,
                    "path": request.url.path,
                    "timestamp": datetime.utcnow().isoformat()
                }

        update_data = slot_update.model_dump(exclude_unset=True)

        if "room_size" in update_data:
            update_data["room_size"] = update_data["room_size"].value

        if "status" in update_data:
            update_data["status"] = update_data["status"].value

        for key, value in update_data.items():
            setattr(slot, key, value)

        db.commit()
        db.refresh(slot)

        return {
            "statusCode": 200,
            "message": "Update slot successfully",
            "error": None,
            "data": slot,
            "path": request.url.path,
            "timestamp": datetime.utcnow().isoformat()
        }

    except SQLAlchemyError as e:
        db.rollback()
        return {
            "statusCode": 500,
            "message": "Database Error",
            "error": str(e),
            "data": None,
            "path": request.url.path,
            "timestamp": datetime.utcnow().isoformat()
        }


@app.delete("/boarding-slots/{slot_id}")
def delete_slot(
    slot_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    try:

        slot = db.query(BoardingSlot).filter(
            BoardingSlot.id == slot_id
        ).first()

        if slot is None:
            return {
                "statusCode": 404,
                "message": "Slot not found",
                "error": "Not Found",
                "data": None,
                "path": request.url.path,
                "timestamp": datetime.utcnow().isoformat()
            }

        db.delete(slot)
        db.commit()

        return {
            "statusCode": 200,
            "message": "Delete slot successfully",
            "error": None,
            "data": None,
            "path": request.url.path,
            "timestamp": datetime.utcnow().isoformat()
        }

    except SQLAlchemyError as e:
        db.rollback()
        return {
            "statusCode": 500,
            "message": "Database Error",
            "error": str(e),
            "data": None,
            "path": request.url.path,
            "timestamp": datetime.utcnow().isoformat()
        }