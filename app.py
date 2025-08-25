from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import json
import os
import base64
import time
import random
import re
import zipfile
import tempfile
import shutil
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import List, Dict, Optional
from PIL import Image
from io import BytesIO
from openai import OpenAI
import uvicorn
from datetime import datetime
import traceback
import uuid

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv not installed, continue without it

# Configure comprehensive logging
def setup_logging():
    """Setup comprehensive logging with file rotation and console output"""
    
    # Create logs directory if it doesn't exist
    os.makedirs("logs", exist_ok=True)
    
    # Create logger
    logger = logging.getLogger("image_processing_api")
    logger.setLevel(logging.DEBUG)
    
    # Prevent duplicate handlers
    if logger.handlers:
        logger.handlers.clear()
    
    # Console handler with INFO level
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s'
    )
    console_handler.setFormatter(console_format)
    
    # File handler with DEBUG level and rotation
    file_handler = logging.handlers.RotatingFileHandler(
        "logs/api.log",
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)
    file_format = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s | %(pathname)s:%(lineno)d'
    )
    file_handler.setFormatter(file_format)
    
    # Error file handler for errors only
    error_handler = logging.handlers.RotatingFileHandler(
        "logs/errors.log",
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(file_format)
    
    # Add handlers
    logger.addHandler(console_handler)
    logger.addHandler(file_handler)
    logger.addHandler(error_handler)
    
    return logger

# Setup logging
logger = setup_logging()

# Initialize FastAPI app
app = FastAPI(
    title="Image Processing API",
    description="API for processing fashion images and generating prompts using OpenAI",
    version="1.0.0"
)

# Add CORS middleware for n8n integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure this based on your n8n setup
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# OpenAI API configuration
import os
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "your-openai-api-key-here")
client = OpenAI(api_key=OPENAI_API_KEY)

# File paths - these will be created in temp directories
PROMPT_LIBRARY_FILE = "promptlib.json"
GENDER_FILE = "Genderfile.json"

# Background options with full descriptions (same as original script)
BACKGROUND_OPTIONS_FULL = [
    "Backyard - modern courtyard with clean lines, concrete walkways, potted plants, and geometric sculptures in the background, creating an artistic and minimalistic urban setting 1.3",
    "Hotel Lobby - bright and spacious hotel lobby with light wood paneling, polished floors, modern lighting, and contemporary furniture with minimalist décor, creating a fresh and welcoming atmosphere 1.3",
    "Office1 - high-end corporate office with floor-to-ceiling glass windows, polished marble flooring, contemporary decor, and a sleek reception desk, bathed in natural daylight 1.3",
    "Street1 - modern city street with clean sidewalks, neutral-toned buildings with large glass windows, subtle architectural details, and soft natural lighting creating a balanced and professional atmosphere 1.3",
    "Wooden Pier by the Lake - simple wooden pier with natural wood grain and weathered planks, minimalistic and rustic with soft lighting filtering through nearby trees, offering a clean and calm atmosphere 1.3",
    "Botanical Glasshouse - sunlit glasshouse interior with tall arched windows, large tropical plants, potted greenery, and a stone-tiled floor, dappled sunlight filtering through leaves creating soft light patterns 1.3",
    "Rooftop - modern rooftop with light concrete flooring, glass railings, a few potted plants, and soft shadows cast by nearby structures, overlooking a subtle city skyline 1.3",
    "Sidewalk View - elegant European-style cityscape with classic beige stone buildings, large windows, and greenery-filled window boxes, creating a cozy and urban aesthetic 1.3",
    "Green Tropical Leaves - textured white brick wall adorned with green tropical leaves, exuding an effortlessly chic and modern vibe 1.3",
    "Mediterranean Courtyard - spacious stone steps in a Mediterranean courtyard with greenery, creating a serene and inviting ambiance 1.3",
    "Town Setting - rustic European town setting with warm yellow stucco walls, deep green wooden shutters, cobblestone streets, and vibrant pink bougainvillea cascading from above, creating a dreamy and charming atmosphere 1.3",
    "Garden - open garden with a white picket fence, well-manicured green grass, and soft natural light evenly illuminating the scene, creating a serene and refreshing ambiance 1.3",
    "Courtyard - sunlit outdoor courtyard with blooming bougainvillea tree, rustic stairs, and textured whitewashed walls in a warm European village setting 1.3",
    "Urban Street - modern urban street setting with textured walls, light stone pavement, and subtle background elements like a bicycle and warm sunlight 1.3",
    "Sunny Autumn Street - autumn street with fallen leaves, soft tree shadows, and a calm peaceful atmosphere 1.3",
    "Cobblestone Street - rustic European alley with aged beige walls, wooden windows, and old stone pavement evoking vintage charm 1.3",
    "Vintage Urban - vintage urban background with weathered stone buildings, creeping red vines, and rustic doors in an Armenian town setting 1.3",
    "Rustic Mustard-Yellow Wall - rustic mustard-yellow wall with a traditional wooden window and decorative iron grill, cobblestone pavement underfoot 1.3",
    "European Plaza - elegant and empty European courtyard featuring detailed stone architecture, large arched windows, and clean symmetrical elements with no people in the background, creating a calm and refined setting 1.3",
    "White Stone - urban street with white stone architecture, tall pillars, arched windows, and a clean sidewalk, bathed in soft daylight with no visual clutter or people around, creating a refined and architectural ambiance 1.3",
    "European Street - narrow European street with warm beige stone walls, rustic wooden doors, climbing ivy, scattered terracotta pots, and soft natural daylight casting gentle shadows for a cozy, lived-in Mediterranean vibe 1.3",
    "Seafront - open seafront boardwalk with light wood planks, clear blue water, soft horizon, minimal boats in the distance, and clean sky with gentle breeze 1.3",
    "Courtyard2 - courtyard with terracotta walls, aged wooden doors, stone flooring, arched windows, potted olive trees, and climbing vines bathed in warm natural daylight 1.3",
    "Modern Art - architectural space outside a modern art museum with sharp geometric lines, white concrete walls, glass panels, open plaza flooring, and soft natural light casting defined shadows 1.3",
    "Linen-Draped - minimal space with matte plastered walls in light beige tones, floor-to-ceiling white linen curtains flowing gently, and natural wood flooring — no people or props in the background 1.3",
    "Sandy Coastal - natural setting with soft sand underfoot, wooden dune fencing on both sides, sparse beach grass, and a clear sky above — no people in the background 1.3",
    "Pastel Courtyard - open courtyard with peach and muted yellow walls, light ceramic tiled flooring, arched doorways, and subtle greenery in terracotta pots — no people in the background 1.3",
    "Pebble-Paved Path - detailed pebble stone flooring in light neutral tones, flanked by whitewashed textured walls, rustic wooden doors, potted green plants, and climbing ivy across the corners — no people in the background 1.3",
    "Sunlit Mediterranean Alley - warm pastel-toned stucco walls, stone pavement, arched wooden doorways, green window shutters, and bougainvillea vines climbing the walls — all clearly in focus, no people in the background 1.3",
    "Villa-Style Stone Pathway - textured beige stone pavement, light sandstone walls, arched doorways, climbing vines, and potted plants along the path — all clearly visible and in focus, no people in the background 1.3",
    "Loft-Style Indoor Space - warm red or whitewashed brick walls, tall industrial windows with black metal framing, polished concrete flooring, and a soft leather accent chair or potted plant — no people in the background 1.3",
    "Sunlit City Sidewalk - neutral-toned storefronts, stone pavement, clean signage, planters along the walkway, and natural light 1.3",
    "Whitewashed Villa Terrace - smooth white stucco walls, exposed wooden beams overhead, terracotta ceramic planters with greenery, and patterned floor tiles under soft natural light — no people in the background 1.3",
    "Indoor_Sofa1 - modern indoor setting with dark wooden flooring, a light beige sofa with minimal cushions, and a soft, inviting ambiance 1.3",
    "Indoor_Closet - minimal walk-in closet setting with light wood flooring, clean white walls, and a clothing rack displaying neatly organized neutral-toned garments, with a white handbag placed on the floor 1.3",
    "Indoor_Dining - indoor dining area with light wood flooring, a wooden dining table with cross-legged chairs, greenery in the background, and decorative macrame and vase elements 1.3",
    "Indoor_Landing - simple staircase landing area with soft neutral carpeting, clean white walls, and a set of stairs with a wooden handrail, softly illuminated by natural light from a doorway above 1.3",
    "Indoor_Room1 - indoor modern living space with light wood flooring, a geometric rug, large windows letting in natural daylight, and soft greenery visible outside 1.3",
    "Indoor_Bedroom - simple, clean, and minimalistic bedroom with dark wood flooring, a white bed with neutral bedding, and a small side table beside the bed 1.3",
    "Outdoor_Alley2 - outdoor urban setting with a clean, light-colored wall, black-framed window to the left, and a gray sidewalk at the base of the image, softly illuminated by bright natural daylight 1.3",
    "Outdoor_Dining - outdoor café area with light wood flooring, a smooth beige textured wall, simple wooden chairs, and soft natural daylight filtering through the space 1.3",
    "Outdoor_Alley3 - outdoor street scene with a warm light-colored stone wall, a vintage wooden door with geometric glasswork, and cobblestone flooring, softly illuminated by natural sunlight 1.3",
    "Indoor_Room2 - modern indoor living space with light-colored flooring, neutral walls, a minimalist round coffee table with a white vase containing pampas grass, and soft decorative accents 1.3",
    "Indoor_Room3 - modern minimalist indoor space with light glossy marble flooring, a smooth light gray wall, and a large sheer curtain on the left allowing soft natural light 1.3",
    "Indoor_Sofa2 - modern indoor living space with a smooth white wall, large black-framed windows next to a minimalist white sofa, soft natural daylight pouring in through the windows, and a sleek side table with a vase 1.3",
    "Outdoor_Alley4 - rustic outdoor setting with a weathered white brick wall, large wooden double doors with rich textures and grain, enhanced by bright, lively natural daylight creating vibrant reflections and shadows 1.3",
    "Concrete Wall - raw light grey concrete wall featuring natural speckles, warm-toned wooden plank flooring, and 2 modern black pendant lights hanging above — evoking a minimalist industrial aesthetic 1.3",
    "Wall Panel - editorial-style indoor corner featuring white rectangular wall panel molding, a warm-toned wooden floor with soft gloss, and a tall glass vase with dried beige pampas grass 1.3",
    "Lilac Pot - Mediterranean outdoor setting with textured whitewashed plaster walls, rustic stone steps on the left, a large terracotta urn on the right filled with purple flowers and greenery, and uneven cobbled flooring 1.3",
    "Glass Room - sun-filled indoor conservatory featuring white French doors with clear glass panels, smooth light wood flooring, a white bistro table with a clear vase of flowers and pastries, and lush green garden foliage visible outside 1.3",
    "Granny Room - indoor setting with textured off-white stucco walls, light-toned vintage wood flooring, a rustic wooden dining table with curved chairs, a crocheted table throw, and a muted antique rug 1.3",
    "Pink Flower - sun-drenched cream plaster wall with cascading crimson bougainvillea flowers from the top edge, casting soft floral shadows 1.3",
    "Green Sofa - luxurious indoor setting with a matte charcoal black panelled wall, a plush emerald green velvet sofa, a light grey rug, herringbone dark wood flooring, and a leafy potted plant 1.3",
    "White Wall - indoor industrial studio space with a white painted brick wall, and a gray concrete floor — creating a crisp, neutral-toned modern fashion environment 1.3",
    "Wall Flowers - outdoor setting with a white-painted brick wall and a sparse scattering of soft pink flowers and delicate vine strands gently cascading from the top — offering a minimal, airy, and subtly romantic backdrop 1.3"
]

BACKGROUND_NAMES = [bg.split(' - ')[0] for bg in BACKGROUND_OPTIONS_FULL]

# Response models
from pydantic import BaseModel

class ProcessingResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Dict] = None
    error: Optional[str] = None

class FolderResult(BaseModel):
    folder_id: str
    description: str
    background_suggestion: str
    gender: str
    text: str
    style_image: str

# Request ID middleware for tracking requests
@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """Add unique request ID to each request for tracking"""
    request_id = str(uuid.uuid4())[:8]
    request.state.request_id = request_id
    
    # Log request start
    start_time = time.time()
    logger.info(f"Request {request_id} started: {request.method} {request.url}")
    
    # Process request
    response = await call_next(request)
    
    # Log request completion
    process_time = time.time() - start_time
    logger.info(f"Request {request_id} completed: {response.status_code} in {process_time:.3f}s")
    
    # Add request ID to response headers
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time"] = f"{process_time:.3f}s"
    
    return response

# Utility functions with comprehensive logging
def load_json_file(file_path):
    """Load JSON data from file with logging"""
    logger.debug(f"Loading JSON file: {file_path}")
    try:
        if os.path.exists(file_path):
            with open(file_path, 'r', encoding='utf-8') as file:
                data = json.load(file)
                logger.debug(f"Successfully loaded {file_path}: {len(data)} items")
                return data
        else:
            logger.warning(f"File not found: {file_path}")
            return {}
    except Exception as e:
        logger.error(f"Error loading {file_path}: {e}", exc_info=True)
        return {}

def encode_image_with_resizing(image_path, max_size=1024, quality=85):
    """Resize and encode image to base64 while maintaining aspect ratio with logging"""
    logger.debug(f"Processing image: {image_path}")
    try:
        img = Image.open(image_path)
        if img.mode != 'RGB':
            img = img.convert('RGB')
            logger.debug(f"Converted image to RGB: {image_path}")
        
        original_size = img.size
        if max(original_size) > max_size:
            resize_ratio = max_size / max(original_size)
            new_size = (int(original_size[0] * resize_ratio), int(original_size[1] * resize_ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
            logger.info(f"Resized image {os.path.basename(image_path)}: {original_size} → {new_size}")
        else:
            new_size = original_size
            logger.debug(f"Image {os.path.basename(image_path)} within size limits: {original_size}")
        
        buffer = BytesIO()
        img.save(buffer, format='JPEG', quality=quality, optimize=True)
        base64_image = base64.b64encode(buffer.getvalue()).decode('utf-8')
        
        logger.debug(f"Successfully encoded image {os.path.basename(image_path)} to base64")
        return base64_image, new_size
        
    except Exception as e:
        logger.error(f"Error processing image {image_path}: {e}", exc_info=True)
        raise Exception(f"Error processing image {image_path}: {e}")

def api_call_with_retry(func, *args, max_retries=5, base_delay=2):
    """API calls with exponential backoff retry logic and logging"""
    logger.debug(f"Starting API call with retry logic: {func.__name__}")
    
    for attempt in range(max_retries):
        try:
            logger.debug(f"API call attempt {attempt + 1}/{max_retries}")
            result = func(*args)
            logger.debug(f"API call successful on attempt {attempt + 1}")
            return result
            
        except Exception as e:
            error_str = str(e)
            logger.warning(f"API call attempt {attempt + 1} failed: {e}")
            
            if "rate_limit_exceeded" in error_str.lower() or "429" in error_str:
                if attempt < max_retries - 1:
                    wait_time = base_delay * (2 ** attempt) + random.uniform(0, 1)
                    
                    try:
                        match = re.search(r'Please try again in (\d+\.?\d*)s', error_str)
                        if match:
                            suggested_wait = float(match.group(1))
                            wait_time = max(wait_time, suggested_wait + 1)
                    except:
                        pass
                    
                    logger.info(f"Rate limit hit, waiting {wait_time:.1f}s before retry {attempt + 1}/{max_retries}")
                    time.sleep(wait_time)
                    continue
                else:
                    logger.error(f"Max retries reached for API call: {e}", exc_info=True)
                    raise e
            else:
                logger.error(f"Non-rate-limit error, not retrying: {e}", exc_info=True)
                raise e
    
    logger.error("API call failed after all retries")
    return None

def get_background_suggestions(image_path, prompt_library):
    """Get background suggestions using OpenAI - only from prompt library with logging"""
    logger.info(f"Getting background suggestions for image: {os.path.basename(image_path)}")
    
    def _get_background_suggestions_internal():
        try:
            base64_image, new_size = encode_image_with_resizing(image_path, max_size=1024, quality=85)

            # Get all available background names from prompt library
            available_backgrounds = list(prompt_library.keys())
            logger.debug(f"Available backgrounds: {len(available_backgrounds)} options")
            
            # Create numbered background list for AI context
            background_list = "\n".join([f"{i+1}. {bg}" for i, bg in enumerate(available_backgrounds)])
            
            prompt = f"""Analyze this fashion item and provide the following attributes:
- Product Category (e.g., Top, Dress, Jeans)
- Product Type (e.g., Crop Top, Maxi Dress, Skinny Jeans)
- Occasion (e.g., Casual Wear, Party Wear, Formal Wear, Activewear)
- Fit (e.g., Slim Fit, Oversized, Regular Fit, Bodycon)
- Color (e.g., Red, Blue, Pastel, Printed)
- Pattern/Print (e.g., Solid, Striped, Floral, Graphic)
- Material/Fabric (e.g., Cotton, Denim, Satin, Polyester)
- Sleeve Length (e.g., Sleeveless, Full Sleeves, Half Sleeves)
- Neckline Type (e.g., V-Neck, Crew Neck, Collared)
- Closure Type (e.g., Zipper, Button, Tie-Up)

Based on the clothing style and occasion, suggest ONE most suitable background from this list:
{background_list}

Respond with ONLY the background name (the exact key from the list above).
For example: "Urban street" or "Hotel Lobby_women"
"""

            logger.debug("Sending request to OpenAI for background suggestions")
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": [
                        {"type": "text", "text": "Analyze this fashion item and suggest 1 suitable background by name only."},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
                    ]}
                ],
                max_tokens=50
            )
            
            response_text = response.choices[0].message.content.strip()
            logger.debug(f"OpenAI response for background suggestions: '{response_text}'")
            
            # Extract and clean background names
            suggested_backgrounds = []
            
            # Split by common separators
            potential_names = re.split(r'[,\n\r]', response_text)
            
            for suggestion in potential_names:
                suggestion = suggestion.strip()
                suggestion = re.sub(r'^\d+\.\s*', '', suggestion)  # Remove numbering like "1. "
                suggestion = suggestion.replace('"', '').replace("'", "")  # Remove quotes
                
                # Match against available background names from prompt library
                for bg_name in available_backgrounds:
                    if bg_name.lower() == suggestion.lower():
                        if bg_name not in suggested_backgrounds:
                            suggested_backgrounds.append(bg_name)
                            logger.debug(f"Matched background suggestion: '{suggestion}' → '{bg_name}'")
                        break
            
            logger.info(f"Background suggestions extracted: {suggested_backgrounds}")
            return suggested_backgrounds[:1]  # Return only 1 suggestion
            
        except Exception as e:
            logger.error(f"Error in background suggestions internal function: {e}", exc_info=True)
            raise e
    
    return api_call_with_retry(_get_background_suggestions_internal)

def modify_backgrounds_for_gender(background_suggestions, gender):
    """Modify background suggestions based on gender with logging"""
    logger.debug(f"Modifying backgrounds for gender: {gender}, suggestions: {background_suggestions}")
    
    if gender and gender.lower() == 'women':
        modified = [bg + '_women' for bg in background_suggestions]
        logger.debug(f"Modified backgrounds for women: {modified}")
        return modified
    
    logger.debug(f"No modification needed for gender: {gender}")
    return background_suggestions

def find_matching_prompt(background_name, prompt_library):
    """Find matching prompt in library, with fallback options and logging"""
    logger.debug(f"Finding matching prompt for background: {background_name}")
    
    # Priority 1: Try exact match
    for prompt_key in prompt_library.keys():
        if prompt_key.lower() == background_name.lower():
            logger.debug(f"Exact match found: {background_name} → {prompt_key}")
            return prompt_library[prompt_key], prompt_key
    
    # Priority 2: If background has _women, try without it
    if background_name.endswith('_women'):
        base_name = background_name[:-7]  # Remove '_women'
        logger.debug(f"Trying without _women suffix: {background_name} → {base_name}")
        for prompt_key in prompt_library.keys():
            if prompt_key.lower() == base_name.lower():
                logger.debug(f"Match found without _women: {base_name} → {prompt_key}")
                return prompt_library[prompt_key], prompt_key
    
    # Priority 3: Try partial match
    for prompt_key in prompt_library.keys():
        if (background_name.lower() in prompt_key.lower() or 
            prompt_key.lower() in background_name.lower()):
            logger.debug(f"Partial match found: {background_name} → {prompt_key}")
            return prompt_library[prompt_key], prompt_key
    
    logger.warning(f"No matching prompt found for background: {background_name}")
    return None, None

def detect_gender_from_image(image_path):
    """Detect gender from the person/model in the image using OpenAI with logging"""
    logger.info(f"Detecting gender from image: {os.path.basename(image_path)}")
    
    def _detect_gender_internal():
        try:
            base64_image, new_size = encode_image_with_resizing(image_path, max_size=1024, quality=85)

            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": """You are a visual analysis expert. Your task is to identify the gender of the person/model in the image.

IMPORTANT RULES:
- Look at the PERSON/MODEL in the image, not the clothing
- Analyze facial features, body structure, and overall appearance
- Consider hair style, facial features, body proportions
- Focus on the human subject, not the garments they're wearing
- If you can see a face, use facial features as the primary indicator

Respond with ONLY 'Men' or 'Women' based on the person's gender."""},
                    {"role": "user", "content": [
                        {"type": "text", "text": "What is the gender of the person/model in this image? Look at the person themselves, not their clothing. Respond with only 'Men' or 'Women'."},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
                    ]}
                ],
                max_tokens=15
            )
            
            response_text = response.choices[0].message.content.strip()
            logger.debug(f"OpenAI gender detection response: '{response_text}'")
            
            # Check for 'women' first since 'men' is a substring of 'women'
            if 'women' in response_text.lower():
                logger.info(f"Gender detected: Women")
                return 'Women'
            elif 'men' in response_text.lower():
                logger.info(f"Gender detected: Men")
                return 'Men'
            else:
                logger.warning(f"Could not parse gender from response: '{response_text}'")
                return None
                
        except Exception as e:
            logger.error(f"Error in gender detection internal function: {e}", exc_info=True)
            raise e
    
    return api_call_with_retry(_detect_gender_internal)

def select_all_images_per_folder(base_folder):
    """Select all images from each subfolder with logging, handles both nested and flat structures"""
    logger.info(f"Selecting images from base folder: {base_folder}")
    logger.info(f"Base folder exists: {os.path.exists(base_folder)}")
    logger.info(f"Base folder is directory: {os.path.isdir(base_folder)}")
    
    folder_images = {}
    
    if not os.path.exists(base_folder):
        logger.error(f"Base folder not found: {base_folder}")
        return folder_images
        
    logger.debug(f"Scanning base folder: {base_folder}")
    items = os.listdir(base_folder)
    logger.debug(f"Items in base folder: {items}")
    
    # Check if this is a flat structure (all items are files) or nested structure (has directories)
    has_directories = any(os.path.isdir(os.path.join(base_folder, item)) for item in items)
    
    if has_directories:
        logger.info("Detected nested folder structure")
        # Process nested folders as before
        for folder in sorted(items):
            folder_path = os.path.join(base_folder, folder)
            logger.debug(f"Checking item: {folder} (path: {folder_path})")
            
            if os.path.isdir(folder_path):
                logger.debug(f"Item is directory: {folder}")
                try:
                    # Get all image files
                    all_files = os.listdir(folder_path)
                    logger.debug(f"Files in {folder}: {all_files}")
                    
                    image_files = [img for img in all_files 
                                  if img.lower().endswith(('.jpg', '.png', '.jpeg'))]
                    logger.debug(f"Image files in {folder}: {image_files}")
                    
                    if not image_files:
                        logger.warning(f"No images found in folder: {folder}")
                        continue
                    
                    # Sort images and prioritize MODEL images first
                    image_files.sort()
                    
                    # Reorder to put MODEL images first
                    model_images = [img for img in image_files if 'MODEL' in img.upper()]
                    other_images = [img for img in image_files if 'MODEL' not in img.upper()]
                    sorted_images = model_images + other_images
                    
                    # Create full paths for all images
                    image_paths = [os.path.join(folder_path, img) for img in sorted_images]
                    folder_images[folder] = image_paths
                    
                    logger.info(f"Folder {folder}: {len(image_paths)} images selected ({len(model_images)} model images)")
                    
                except Exception as e:
                    logger.error(f"Error accessing folder {folder}: {e}", exc_info=True)
                    continue
    else:
        logger.info("Detected flat structure - creating virtual folders")
        # Handle flat structure - create virtual folders based on image names
        all_files = [item for item in items if os.path.isfile(os.path.join(base_folder, item))]
        image_files = [img for img in all_files if img.lower().endswith(('.jpg', '.png', '.jpeg'))]
        
        if not image_files:
            logger.warning("No image files found in flat structure")
            return folder_images
        
        logger.info(f"Found {len(image_files)} images in flat structure")
        
        # Group images by common prefixes or create individual folders
        if len(image_files) == 1:
            # Single image - create a folder with the image name
            image_name = os.path.splitext(image_files[0])[0]
            folder_name = f"single_{image_name}"
            image_paths = [os.path.join(base_folder, image_files[0])]
            folder_images[folder_name] = image_paths
            logger.info(f"Created single image folder: {folder_name}")
            
        else:
            # Multiple images - try to group them intelligently
            # First, try to find common prefixes
            prefixes = {}
            for img in image_files:
                # Remove extension and common suffixes
                base_name = os.path.splitext(img)[0]
                # Remove common suffixes like _001, _002, etc.
                clean_name = re.sub(r'_\d+$', '', base_name)
                if clean_name not in prefixes:
                    prefixes[clean_name] = []
                prefixes[clean_name].append(img)
            
            # Create folders for each prefix group
            for prefix, images in prefixes.items():
                if len(images) == 1:
                    folder_name = f"single_{prefix}"
                else:
                    folder_name = f"group_{prefix}"
                
                # Sort images and prioritize MODEL images first
                images.sort()
                model_images = [img for img in images if 'MODEL' in img.upper()]
                other_images = [img for img in images if 'MODEL' not in img.upper()]
                sorted_images = model_images + other_images
                
                # Create full paths for all images
                image_paths = [os.path.join(base_folder, img) for img in sorted_images]
                folder_images[folder_name] = image_paths
                
                logger.info(f"Created folder {folder_name}: {len(image_paths)} images ({len(model_images)} model images)")
    
    logger.info(f"Total folders processed: {len(folder_images)}")
    return folder_images

def generate_comprehensive_folder_description(image_paths):
    """Generate a comprehensive clothing description for an entire folder by analyzing all images with logging"""
    logger.info(f"Generating comprehensive description for folder with {len(image_paths)} images")
    
    def _generate_comprehensive_description_internal():
        try:
            # Analyze first image to get base description
            first_image_path = image_paths[0]
            logger.debug(f"Analyzing first image: {os.path.basename(first_image_path)}")
            
            base64_image, new_size = encode_image_with_resizing(first_image_path, max_size=1024, quality=85)

            prompt = """You are a fashion analysis expert. Analyze this image and provide a comprehensive clothing description.

IMPORTANT: This image is part of a folder containing multiple images of the same outfit from different angles. Your task is to provide the MOST COMPLETE and ACCURATE description possible by carefully examining all visible details.

Describe the outfit in this exact format:
'Wearing a [color] [fit] [type of upper clothing] with [notable design/detail], paired with [color] [fit] [type of lower clothing] with [notable design/detail], and completed with [footwear].'

RULES:
- Be as specific as possible about colors, fits, and details
- If you can see multiple angles or details, incorporate them all
- If any part is unclear, make the best educated guess based on visible elements
- Focus on the main outfit pieces, not accessories
- Start directly with 'Wearing a...' (no 'The person' or similar)
- Keep the description concise and focused on the main outfit elements"""

            logger.debug("Sending request to OpenAI for base description")
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": [
                        {"type": "text", "text": "Analyze this fashion image and provide the most comprehensive clothing description possible."},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
                    ]}
                ],
                max_tokens=150
            )
            
            base_description = response.choices[0].message.content.strip()
            logger.debug(f"Base description generated: {base_description[:100]}...")
            
            # If there are additional images, analyze them to enhance the description
            if len(image_paths) > 1:
                logger.info(f"Analyzing {len(image_paths)-1} additional images for enhanced description")
                
                # Analyze additional images to get more details
                additional_details = []
                for i, img_path in enumerate(image_paths[1:], 1):
                    try:
                        logger.debug(f"Analyzing additional image {i}: {os.path.basename(img_path)}")
                        base64_img, _ = encode_image_with_resizing(img_path, max_size=1024, quality=85)
                        
                        detail_prompt = f"""This is image {i+1} of the same outfit. The base description is: "{base_description}"

Analyze this additional image and provide ONLY NEW or CLARIFYING details about the outfit that weren't clear in the base description. 
Focus on:
- Additional colors or patterns
- Better fit descriptions
- More specific fabric details
- Clearer footwear description
- Any missing details

If this image doesn't add new information, respond with "No additional details."
If it does add information, provide ONLY the new details in a brief format."""

                        detail_response = client.chat.completions.create(
                            model="gpt-4o-mini",
                            messages=[
                                {"role": "system", "content": detail_prompt},
                                {"role": "user", "content": [
                                    {"type": "text", "text": "Analyze this additional image of the same outfit for new details."},
                                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"}}
                                ]}
                            ],
                            max_tokens=100
                        )
                        
                        detail_text = detail_response.choices[0].message.content.strip()
                        if detail_text and "No additional details" not in detail_text:
                            additional_details.append(detail_text)
                            logger.debug(f"Additional details found from image {i}: {detail_text}")
                        else:
                            logger.debug(f"No additional details from image {i}")
                        
                        # Small delay between API calls
                        time.sleep(0.5)
                        
                    except Exception as e:
                        logger.warning(f"Error analyzing additional image {i}: {e}", exc_info=True)
                        continue
                
                # Combine base description with additional details
                if additional_details:
                    enhanced_description = base_description
                    for detail in additional_details:
                        # Simple enhancement - append significant new details
                        if len(detail) > 10:  # Only add substantial details
                            enhanced_description += f" {detail}"
                    
                    logger.info(f"Enhanced description created with {len(additional_details)} additional details")
                    return enhanced_description
                else:
                    logger.info("No additional details found, using base description")
        
            return base_description
            
        except Exception as e:
            logger.error(f"Error in comprehensive description internal function: {e}", exc_info=True)
            raise e
    
    return api_call_with_retry(_generate_comprehensive_description_internal)

def clean_description(description):
    """Clean up description by removing verbose bullet points and keeping only the main description with logging"""
    logger.debug(f"Cleaning description: {description[:100]}...")
    
    # Split by common separators that indicate additional details
    parts = description.split(' - ')
    
    # Take only the first part (the main description)
    main_description = parts[0].strip()
    
    # Remove any remaining bullet points or verbose text
    if '\n' in main_description:
        main_description = main_description.split('\n')[0].strip()
    
    logger.debug(f"Cleaned description: {main_description[:100]}...")
    return main_description

def process_zip_file(zip_file_path: str, temp_dir: str):
    """Process the uploaded zip file and return results with comprehensive logging"""
    logger.info(f"Starting zip file processing: {zip_file_path}")
    
    try:
        # Extract zip file
        logger.debug(f"Extracting zip file to: {temp_dir}")
        with zipfile.ZipFile(zip_file_path, 'r') as zip_ref:
            zip_ref.extractall(temp_dir)
        
        logger.info(f"Successfully extracted zip file to: {temp_dir}")
        
        # List extracted contents
        extracted_files = []
        extracted_dirs = []
        for root, dirs, files in os.walk(temp_dir):
            extracted_dirs.extend(dirs)
            for file in files:
                extracted_files.append(os.path.join(root, file))
        logger.debug(f"Extracted {len(extracted_files)} files from zip")
        logger.debug(f"Extracted {len(extracted_dirs)} directories from zip")
        logger.debug(f"Directory structure: {os.listdir(temp_dir)}")
        
        # Log the actual structure for debugging
        for item in os.listdir(temp_dir):
            item_path = os.path.join(temp_dir, item)
            if os.path.isdir(item_path):
                logger.debug(f"Directory: {item} - contains: {os.listdir(item_path)}")
            else:
                logger.debug(f"File: {item}")
        
        # Load prompt library (you'll need to provide this or create a default one)
        logger.debug("Loading prompt library")
        prompt_library = load_json_file(PROMPT_LIBRARY_FILE)
        if not prompt_library:
            logger.warning("No prompt library found, creating default")
            # Create a default prompt library if none exists
            prompt_library = {
                "Urban Street": "Wearing, in a modern urban street setting with clean architecture and natural lighting",
                "Hotel Lobby": "Wearing, in a bright hotel lobby with modern decor and natural lighting",
                "Office": "Wearing, in a corporate office setting with professional atmosphere",
                "Garden": "Wearing, in a beautiful garden setting with natural greenery and soft lighting"
            }
        
        # Process images from extracted folders
        logger.info("Selecting images from extracted folders")
        
        # Add more detailed logging before calling the function
        logger.info(f"Temp directory contents: {os.listdir(temp_dir)}")
        for item in os.listdir(temp_dir):
            item_path = os.path.join(temp_dir, item)
            if os.path.isdir(item_path):
                logger.info(f"Found directory: {item}")
                logger.info(f"Directory contents: {os.listdir(item_path)}")
            else:
                logger.info(f"Found file: {item}")
        
        folder_images = select_all_images_per_folder(temp_dir)
        
        if not folder_images:
            raise Exception("No valid images found in zip file. Please ensure the zip contains image files (.jpg, .png, .jpeg) either in folders or directly in the zip.")
        
        logger.info(f"Found {len(folder_images)} folders to process")
        results = []
        
        for folder_name, image_paths in folder_images.items():
            try:
                logger.info(f"Processing folder: {folder_name} with {len(image_paths)} images")
                
                # Process first image to get gender and background
                first_image_path = image_paths[0]
                
                # Detect gender
                logger.debug(f"Detecting gender for folder: {folder_name}")
                detected_gender = detect_gender_from_image(first_image_path)
                gender = detected_gender if detected_gender else "Unknown"
                logger.info(f"Gender detected for {folder_name}: {gender}")
                
                # Get background suggestion
                logger.debug(f"Getting background suggestion for folder: {folder_name}")
                background_suggestions = get_background_suggestions(first_image_path, prompt_library)
                selected_background = background_suggestions[0] if background_suggestions else ""
                logger.info(f"Background suggestion for {folder_name}: {selected_background}")
                
                # Generate comprehensive description
                logger.debug(f"Generating comprehensive description for folder: {folder_name}")
                comprehensive_description = generate_comprehensive_folder_description(image_paths)
                clean_comprehensive_description = clean_description(comprehensive_description)
                logger.info(f"Description generated for {folder_name}: {clean_comprehensive_description[:100]}...")
                
                # Modify background based on gender
                modified_background = modify_backgrounds_for_gender([selected_background], gender)[0] if selected_background else ""
                
                # Find matching prompt
                logger.debug(f"Finding matching prompt for folder: {folder_name}")
                selected_prompt = None
                selected_style_image = ""
                
                if modified_background:
                    prompt, prompt_key = find_matching_prompt(modified_background, prompt_library)
                    if prompt:
                        selected_prompt = prompt
                        selected_style_image = prompt_key
                        logger.debug(f"Prompt found for {folder_name}: {prompt_key}")
                
                # Generate final prompt text
                if selected_prompt:
                    final_text = selected_prompt.replace("Wearing,", f"{clean_comprehensive_description},")
                    final_text = final_text.replace("wearing,", f"{clean_comprehensive_description},")
                    final_text = final_text.replace("Wearing", clean_comprehensive_description)
                    final_text = final_text.replace("wearing", clean_comprehensive_description)
                    logger.debug(f"Final prompt text generated for {folder_name}")
                else:
                    logger.warning(f"No matching prompt found for {folder_name}, using description only")
                    final_text = clean_comprehensive_description
                
                # Create result
                folder_result = {
                    "folder_id": folder_name,
                    "description": clean_comprehensive_description,
                    "background_suggestion": modified_background,
                    "gender": gender,
                    "text": final_text,
                    "style_image": selected_style_image
                }
                
                results.append(folder_result)
                logger.info(f"Successfully processed folder: {folder_name}")
                
            except Exception as e:
                logger.error(f"Error processing folder {folder_name}: {e}", exc_info=True)
                # Add error result
                error_result = {
                    "folder_id": folder_name,
                    "description": f"Error: {str(e)}",
                    "background_suggestion": "",
                    "gender": "",
                    "text": f"Error: {str(e)}",
                    "style_image": ""
                }
                results.append(error_result)
        
        logger.info(f"Zip file processing completed. {len(results)} folders processed")
        return results
        
    except Exception as e:
        logger.error(f"Error processing zip file: {str(e)}", exc_info=True)
        raise Exception(f"Error processing zip file: {str(e)}")

# API endpoints with logging
@app.get("/")
async def root():
    """Root endpoint with API information"""
    logger.info("Root endpoint accessed")
    return {
        "message": "Image Processing API",
        "version": "1.0.0",
        "description": "API for processing fashion images and generating prompts using OpenAI",
        "endpoints": {
            "/": "API information",
            "/process-images": "Process uploaded zip file with images",
            "/health": "Health check endpoint"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    logger.debug("Health check endpoint accessed")
    return {"status": "healthy", "timestamp": time.time()}

@app.post("/process-images", response_model=ProcessingResponse)
async def process_images(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Zip file containing image folders")
):
    """Process uploaded zip file containing fashion images with comprehensive logging"""
    
    request_id = getattr(request.state, 'request_id', 'unknown')
    logger.info(f"Request {request_id}: Processing images from file: {file.filename}")
    
    # Validate file type
    if not file.filename.endswith('.zip'):
        logger.warning(f"Request {request_id}: Invalid file type: {file.filename}")
        raise HTTPException(status_code=400, detail="File must be a ZIP file")
    
    # Log file details
    logger.info(f"Request {request_id}: File size: {file.size} bytes, Content-Type: {file.content_type}")
    
    try:
        # Create temporary directory
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_dir_path = Path(temp_dir)
            logger.debug(f"Request {request_id}: Created temp directory: {temp_dir}")
            
            # Save uploaded file
            zip_file_path = temp_dir_path / "uploaded.zip"
            logger.debug(f"Request {request_id}: Saving uploaded file to: {zip_file_path}")
            
            with open(zip_file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            
            logger.info(f"Request {request_id}: File saved successfully, starting processing")
            
            # Process the zip file
            start_time = time.time()
            results = process_zip_file(str(zip_file_path), temp_dir)
            process_time = time.time() - start_time
            
            logger.info(f"Request {request_id}: Processing completed in {process_time:.3f}s")
            
            # Clean up
            if os.path.exists(zip_file_path):
                os.remove(zip_file_path)
                logger.debug(f"Request {request_id}: Cleaned up temporary zip file")
            
            logger.info(f"Request {request_id}: Successfully processed {len(results)} folders")
            
            return ProcessingResponse(
                success=True,
                message=f"Successfully processed {len(results)} folders",
                data={
                    "total_folders": len(results),
                    "results": results,
                    "processing_time": f"{process_time:.3f}s",
                    "request_id": request_id
                }
            )
            
    except Exception as e:
        logger.error(f"Request {request_id}: Error processing images: {e}", exc_info=True)
        return ProcessingResponse(
            success=False,
            message="Error processing images",
            error=str(e)
        )

# Error handlers with logging
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler with logging"""
    request_id = getattr(request.state, 'request_id', 'unknown')
    logger.error(f"Request {request_id}: Unhandled exception: {exc}", exc_info=True)
    
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "message": "Internal server error",
            "error": str(exc),
            "request_id": request_id
        }
    )

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """HTTP exception handler with logging"""
    request_id = getattr(request.state, 'request_id', 'unknown')
    logger.warning(f"Request {request_id}: HTTP exception {exc.status_code}: {exc.detail}")
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "message": exc.detail,
            "status_code": exc.status_code,
            "request_id": request_id
        }
    )

if __name__ == "__main__":
    logger.info("Starting Image Processing API...")
    logger.info(f"OpenAI API Key configured: {'Yes' if OPENAI_API_KEY != 'your-actual-api-key-here' else 'No'}")
    logger.info(f"Prompt library file: {PROMPT_LIBRARY_FILE}")
    logger.info(f"Gender file: {GENDER_FILE}")
    
    try:
        uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
    except Exception as e:
        logger.error(f"Failed to start API: {e}", exc_info=True)
        sys.exit(1) 