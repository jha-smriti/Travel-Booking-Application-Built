from fastapi import FastAPI, APIRouter, HTTPException, Depends, status, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timedelta, timezone
import jwt
import bcrypt
from enum import Enum
import random


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI(title="Travel Booking API", version="1.0.0")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# JWT Settings
JWT_SECRET = "travel_booking_secret_key_2024"
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

# Security
security = HTTPBearer()

# Enums
class BookingStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"

class HotelCategory(str, Enum):
    BUDGET = "budget"
    BOUTIQUE = "boutique"
    LUXURY = "luxury"
    RESORT = "resort"
    BUSINESS = "business"

class RoomType(str, Enum):
    STANDARD = "standard"
    DELUXE = "deluxe"
    SUITE = "suite"
    PRESIDENTIAL = "presidential"

# Pydantic Models
class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    full_name: str
    phone: Optional[str] = None
    date_of_birth: Optional[str] = None
    nationality: Optional[str] = None
    passport_number: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_active: bool = True
    loyalty_points: int = 0
    preferred_currency: str = "USD"
    travel_preferences: Dict[str, Any] = Field(default_factory=dict)

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    phone: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class Hotel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: str
    category: HotelCategory
    star_rating: int = Field(ge=1, le=5)
    address: str
    city: str
    country: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    amenities: List[str] = Field(default_factory=list)
    images: List[str] = Field(default_factory=list)
    contact_info: Dict[str, str] = Field(default_factory=dict)
    average_rating: float = 0.0
    total_reviews: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_active: bool = True

class Room(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    hotel_id: str
    room_type: RoomType
    room_number: str
    capacity: int
    base_price: float
    currency: str = "USD"
    amenities: List[str] = Field(default_factory=list)
    images: List[str] = Field(default_factory=list)
    size_sqm: Optional[int] = None
    description: str
    is_available: bool = True

class SearchQuery(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: Optional[str] = None
    destination: str
    check_in_date: str
    check_out_date: str
    guests: int = 1
    room_type: Optional[RoomType] = None
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    star_rating: Optional[int] = None
    amenities: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Booking(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    hotel_id: str
    room_id: str
    guest_details: Dict[str, Any]
    check_in_date: str
    check_out_date: str
    total_nights: int
    room_rate: float
    total_amount: float
    currency: str = "USD"
    status: BookingStatus = BookingStatus.PENDING
    payment_status: str = "pending"
    payment_method: Optional[str] = None
    booking_reference: str = Field(default_factory=lambda: f"TRV{random.randint(100000, 999999)}")
    special_requests: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class BookingCreate(BaseModel):
    hotel_id: str
    room_id: str
    check_in_date: str
    check_out_date: str
    guest_details: Dict[str, Any]
    special_requests: Optional[str] = None
    payment_method: str = "mock_stripe"

class Review(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    hotel_id: str
    booking_id: str
    rating: int = Field(ge=1, le=5)
    title: str
    comment: str
    categories: Dict[str, int] = Field(default_factory=dict)  # cleanliness, service, location, etc.
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_verified: bool = True

class ReviewCreate(BaseModel):
    hotel_id: str
    booking_id: str
    rating: int = Field(ge=1, le=5)
    title: str
    comment: str
    categories: Dict[str, int] = Field(default_factory=dict)

# Authentication Functions
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return encoded_jwt

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid authentication credentials")
        user = await db.users.find_one({"id": user_id})
        if user is None:
            raise HTTPException(status_code=401, detail="User not found")
        return User(**user)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

async def get_current_user_optional(credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False))):
    if credentials is None:
        return None
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            return None
        user = await db.users.find_one({"id": user_id})
        if user is None:
            return None
        return User(**user)
    except (jwt.ExpiredSignatureError, jwt.JWTError):
        return None

# Routes

# Authentication Routes
@api_router.post("/auth/register", response_model=Dict[str, Any])
async def register(user_data: UserCreate):
    # Check if user exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create user
    hashed_password = hash_password(user_data.password)
    user = User(
        email=user_data.email,
        full_name=user_data.full_name,
        phone=user_data.phone
    )
    
    user_dict = user.dict()
    user_dict["password"] = hashed_password
    
    await db.users.insert_one(user_dict)
    
    # Create access token
    access_token = create_access_token(data={"sub": user.id})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }

@api_router.post("/auth/login", response_model=Dict[str, Any])
async def login(user_data: UserLogin):
    user = await db.users.find_one({"email": user_data.email})
    if not user or not verify_password(user_data.password, user["password"]):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    
    access_token = create_access_token(data={"sub": user["id"]})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": User(**user)
    }

@api_router.get("/auth/me", response_model=User)
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    return current_user

# Hotel Routes
@api_router.get("/hotels", response_model=List[Hotel])
async def get_hotels(
    city: Optional[str] = None,
    category: Optional[HotelCategory] = None,
    min_rating: Optional[float] = None,
    limit: int = Query(20, le=100)
):
    query = {"is_active": True}
    if city:
        query["city"] = {"$regex": city, "$options": "i"}
    if category:
        query["category"] = category
    if min_rating:
        query["average_rating"] = {"$gte": min_rating}
    
    hotels = await db.hotels.find(query).limit(limit).to_list(length=None)
    return [Hotel(**hotel) for hotel in hotels]

@api_router.get("/hotels/{hotel_id}", response_model=Hotel)
async def get_hotel(hotel_id: str):
    hotel = await db.hotels.find_one({"id": hotel_id})
    if not hotel:
        raise HTTPException(status_code=404, detail="Hotel not found")
    return Hotel(**hotel)

@api_router.get("/hotels/{hotel_id}/rooms", response_model=List[Room])
async def get_hotel_rooms(hotel_id: str):
    rooms = await db.rooms.find({"hotel_id": hotel_id, "is_available": True}).to_list(length=None)
    return [Room(**room) for room in rooms]

# Search Routes
@api_router.post("/search", response_model=Dict[str, Any])
async def search_hotels(search_query: SearchQuery, current_user: Optional[User] = Depends(get_current_user_optional)):
    # Save search query for analytics
    search_dict = search_query.dict()
    if current_user:
        search_dict["user_id"] = current_user.id
    
    await db.searches.insert_one(search_dict)
    
    # Build hotel search query
    hotel_query = {"is_active": True}
    if search_query.destination:
        hotel_query["$or"] = [
            {"city": {"$regex": search_query.destination, "$options": "i"}},
            {"country": {"$regex": search_query.destination, "$options": "i"}},
            {"name": {"$regex": search_query.destination, "$options": "i"}}
        ]
    
    if search_query.star_rating:
        hotel_query["star_rating"] = {"$gte": search_query.star_rating}
    
    # Get hotels
    hotels = await db.hotels.find(hotel_query).limit(50).to_list(length=None)
    
    # Get available rooms for each hotel
    results = []
    for hotel in hotels:
        rooms = await db.rooms.find({
            "hotel_id": hotel["id"],
            "is_available": True
        }).to_list(length=None)
        
        # Filter rooms by criteria
        filtered_rooms = []
        for room in rooms:
            if search_query.room_type and room["room_type"] != search_query.room_type:
                continue
            if search_query.min_price and room["base_price"] < search_query.min_price:
                continue
            if search_query.max_price and room["base_price"] > search_query.max_price:
                continue
            filtered_rooms.append(Room(**room))
        
        if filtered_rooms:
            results.append({
                "hotel": Hotel(**hotel),
                "available_rooms": filtered_rooms
            })
    
    return {
        "search_query": search_query,
        "results": results,
        "total_results": len(results)
    }

# Booking Routes
@api_router.post("/bookings", response_model=Booking)
async def create_booking(booking_data: BookingCreate, current_user: User = Depends(get_current_user)):
    # Validate hotel and room exist
    hotel = await db.hotels.find_one({"id": booking_data.hotel_id})
    if not hotel:
        raise HTTPException(status_code=404, detail="Hotel not found")
    
    room = await db.rooms.find_one({"id": booking_data.room_id, "hotel_id": booking_data.hotel_id})
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    
    # Calculate booking details
    check_in = datetime.fromisoformat(booking_data.check_in_date)
    check_out = datetime.fromisoformat(booking_data.check_out_date)
    total_nights = (check_out - check_in).days
    
    if total_nights <= 0:
        raise HTTPException(status_code=400, detail="Invalid date range")
    
    total_amount = room["base_price"] * total_nights
    
    # Create booking
    booking = Booking(
        user_id=current_user.id,
        hotel_id=booking_data.hotel_id,
        room_id=booking_data.room_id,
        guest_details=booking_data.guest_details,
        check_in_date=booking_data.check_in_date,
        check_out_date=booking_data.check_out_date,
        total_nights=total_nights,
        room_rate=room["base_price"],
        total_amount=total_amount,
        special_requests=booking_data.special_requests,
        payment_method=booking_data.payment_method,
        status=BookingStatus.CONFIRMED,  # Mock confirmation
        payment_status="completed"  # Mock payment
    )
    
    await db.bookings.insert_one(booking.dict())
    
    # Update user loyalty points
    await db.users.update_one(
        {"id": current_user.id},
        {"$inc": {"loyalty_points": int(total_amount * 0.1)}}  # 10% of amount as points
    )
    
    return booking

@api_router.get("/bookings", response_model=List[Booking])
async def get_user_bookings(current_user: User = Depends(get_current_user)):
    bookings = await db.bookings.find({"user_id": current_user.id}).to_list(length=None)
    return [Booking(**booking) for booking in bookings]

@api_router.get("/bookings/{booking_id}", response_model=Dict[str, Any])
async def get_booking(booking_id: str, current_user: User = Depends(get_current_user)):
    booking = await db.bookings.find_one({"id": booking_id, "user_id": current_user.id})
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    
    # Get hotel and room details
    hotel = await db.hotels.find_one({"id": booking["hotel_id"]})
    room = await db.rooms.find_one({"id": booking["room_id"]})
    
    return {
        "booking": Booking(**booking),
        "hotel": Hotel(**hotel) if hotel else None,
        "room": Room(**room) if room else None
    }

# Review Routes
@api_router.post("/reviews", response_model=Review)
async def create_review(review_data: ReviewCreate, current_user: User = Depends(get_current_user)):
    # Verify user has a completed booking for this hotel
    booking = await db.bookings.find_one({
        "id": review_data.booking_id,
        "user_id": current_user.id,
        "hotel_id": review_data.hotel_id,
        "status": BookingStatus.COMPLETED
    })
    
    if not booking:
        raise HTTPException(status_code=400, detail="Can only review hotels you have stayed at")
    
    # Check if review already exists
    existing_review = await db.reviews.find_one({
        "user_id": current_user.id,
        "booking_id": review_data.booking_id
    })
    
    if existing_review:
        raise HTTPException(status_code=400, detail="Review already exists for this booking")
    
    review = Review(
        user_id=current_user.id,
        hotel_id=review_data.hotel_id,
        booking_id=review_data.booking_id,
        rating=review_data.rating,
        title=review_data.title,
        comment=review_data.comment,
        categories=review_data.categories
    )
    
    await db.reviews.insert_one(review.dict())
    
    # Update hotel average rating
    reviews = await db.reviews.find({"hotel_id": review_data.hotel_id}).to_list(length=None)
    avg_rating = sum(r["rating"] for r in reviews) / len(reviews)
    
    await db.hotels.update_one(
        {"id": review_data.hotel_id},
        {
            "$set": {"average_rating": round(avg_rating, 1)},
            "$inc": {"total_reviews": 1}
        }
    )
    
    return review

@api_router.get("/hotels/{hotel_id}/reviews", response_model=List[Dict[str, Any]])
async def get_hotel_reviews(hotel_id: str, limit: int = Query(20, le=100)):
    reviews = await db.reviews.find({"hotel_id": hotel_id}).limit(limit).to_list(length=None)
    
    result = []
    for review in reviews:
        user = await db.users.find_one({"id": review["user_id"]})
        result.append({
            "review": Review(**review),
            "user_name": user["full_name"] if user else "Anonymous"
        })
    
    return result

# Analytics Routes
@api_router.get("/analytics/dashboard", response_model=Dict[str, Any])
async def get_analytics_dashboard(current_user: User = Depends(get_current_user)):
    # User's booking statistics
    total_bookings = await db.bookings.count_documents({"user_id": current_user.id})
    total_spent = await db.bookings.aggregate([
        {"$match": {"user_id": current_user.id}},
        {"$group": {"_id": None, "total": {"$sum": "$total_amount"}}}
    ]).to_list(length=None)
    
    # User's search history
    recent_searches = await db.searches.find({"user_id": current_user.id}).sort("created_at", -1).limit(5).to_list(length=None)
    
    # Recommended hotels based on search history
    search_destinations = [s.get("destination", "").lower() for s in recent_searches]
    recommended_hotels = []
    if search_destinations:
        common_destination = max(set(search_destinations), key=search_destinations.count)
        recommended_hotels = await db.hotels.find({
            "$or": [
                {"city": {"$regex": common_destination, "$options": "i"}},
                {"country": {"$regex": common_destination, "$options": "i"}}
            ],
            "is_active": True
        }).limit(5).to_list(length=None)
    
    return {
        "user_stats": {
            "total_bookings": total_bookings,
            "total_spent": total_spent[0]["total"] if total_spent else 0,
            "loyalty_points": current_user.loyalty_points
        },
        "recent_searches": [SearchQuery(**search) for search in recent_searches],
        "recommended_hotels": [Hotel(**hotel) for hotel in recommended_hotels]
    }

# Initialize sample data
@api_router.post("/init-data")
async def initialize_sample_data():
    # Check if data already exists
    hotel_count = await db.hotels.count_documents({})
    if hotel_count > 0:
        return {"message": "Sample data already exists"}
    
    # Sample hotels with images from vision_expert_agent
    sample_hotels = [
        {
            **Hotel(
                name="Paradise Resort & Spa",
                description="Luxury tropical resort with pristine pools and palm trees",
                category=HotelCategory.RESORT,
                star_rating=5,
                address="123 Paradise Beach",
                city="Bali",
                country="Indonesia",
                amenities=["Pool", "Spa", "Beach Access", "Restaurant", "Bar", "Gym", "WiFi"],
                images=["https://images.unsplash.com/photo-1549294413-26f195200c16?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2Njl8MHwxfHNlYXJjaHwxfHxsdXh1cnklMjBob3RlbHN8ZW58MHx8fHwxNzU1ODY0MDIxfDA&ixlib=rb-4.1.0&q=85"],
                contact_info={"phone": "+62-123-456789", "email": "info@paradiseresort.com"},
                average_rating=4.8
            ).dict()
        },
        {
            **Hotel(
                name="Modern Luxury Hotel",
                description="Contemporary luxury hotel with stunning pool and modern amenities",
                category=HotelCategory.LUXURY,
                star_rating=5,
                address="456 Modern Ave",
                city="Singapore",
                country="Singapore",
                amenities=["Infinity Pool", "Spa", "Restaurant", "Business Center", "Concierge", "WiFi"],
                images=["https://images.unsplash.com/photo-1650965171703-087486b3a1b0?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2Njl8MHwxfHNlYXJjaHwyfHxsdXh1cnklMjBob3RlbHN8ZW58MHx8fHwxNzU1ODY0MDIxfDA&ixlib=rb-4.1.0&q=85"],
                contact_info={"phone": "+65-987-65432", "email": "info@modernluxury.com"},
                average_rating=4.7
            ).dict()
        },
        {
            **Hotel(
                name="Mountain View Resort",
                description="Scenic mountain resort with breathtaking views and relaxation",
                category=HotelCategory.RESORT,
                star_rating=4,
                address="789 Mountain Trail",
                city="Interlaken",
                country="Switzerland",
                amenities=["Mountain View", "Deck Chairs", "Restaurant", "Hiking", "Spa", "WiFi"],
                images=["https://images.unsplash.com/photo-1445019980597-93fa8acb246c?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2Njl8MHwxfHNlYXJjaHwzfHxsdXh1cnklMjBob3RlbHN8ZW58MHx8fHwxNzU1ODY0MDIxfDA&ixlib=rb-4.1.0&q=85"],
                contact_info={"phone": "+41-33-123456", "email": "info@mountainview.com"},
                average_rating=4.5
            ).dict()
        },
        {
            **Hotel(
                name="Executive Business Hotel",
                description="Premium business hotel with elegant rooms and professional service",
                category=HotelCategory.BUSINESS,
                star_rating=4,
                address="321 Business District",
                city="New York",
                country="USA",
                amenities=["Business Center", "Meeting Rooms", "Restaurant", "Gym", "Concierge", "WiFi"],
                images=["https://images.unsplash.com/photo-1729605412184-8d796f9c6f66?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2Njl8MHwxfHNlYXJjaHw0fHxsdXh1cnklMjBob3RlbHN8ZW58MHx8fHwxNzU1ODY0MDIxfDA&ixlib=rb-4.1.0&q=85"],
                contact_info={"phone": "+1-212-555-0123", "email": "info@executivehotel.com"},
                average_rating=4.3
            ).dict()
        }
    ]
    
    # Insert hotels
    for hotel_data in sample_hotels:
        await db.hotels.insert_one(hotel_data)
    
    # Create sample rooms for each hotel
    hotels = await db.hotels.find({}).to_list(length=None)
    for hotel in hotels:
        sample_rooms = [
            Room(
                hotel_id=hotel["id"],
                room_type=RoomType.STANDARD,
                room_number="101",
                capacity=2,
                base_price=150.0,
                amenities=["WiFi", "TV", "AC"],
                description="Comfortable standard room with modern amenities"
            ),
            Room(
                hotel_id=hotel["id"],
                room_type=RoomType.DELUXE,
                room_number="201",
                capacity=3,
                base_price=250.0,
                amenities=["WiFi", "TV", "AC", "Mini Bar", "Room Service"],
                description="Spacious deluxe room with premium amenities"
            ),
            Room(
                hotel_id=hotel["id"],
                room_type=RoomType.SUITE,
                room_number="301",
                capacity=4,
                base_price=450.0,
                amenities=["WiFi", "TV", "AC", "Mini Bar", "Room Service", "Balcony"],
                description="Luxury suite with separate living area and balcony"
            )
        ]
        
        for room in sample_rooms:
            await db.rooms.insert_one(room.dict())
    
    return {"message": "Sample data initialized successfully"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()