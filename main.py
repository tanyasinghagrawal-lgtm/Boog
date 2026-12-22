import asyncio
import logging
import random
import json
import io
import re
import time
import uuid
import string
import sys
import hashlib
import hmac
import math
from contextlib import asynccontextmanager

# --- RAZORPAY LIVE CONFIGURATION ---
RAZORPAY_KEY_ID = "rzp_live_Tpno3pJ2b96RHp"
RAZORPAY_KEY_SECRET = "fkiYZjW4CrdMJVTyjDe3ZOvY"
RAZORPAY_WEBHOOK_SECRET = "pranav_webhook_secret_2026" # Agar Razorpay dashboard me webhook secret alag rakha hai toh wo yaha daal dena
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import asyncpg
import httpx
from bs4 import BeautifulSoup
from fastapi import FastAPI, Request, Response, HTTPException, Depends, BackgroundTasks, UploadFile, File, Form
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from pywebpush import webpush, WebPushException
import pyotp

# --- GOOGLE AUTH & PUSH CONFIG ---
# --- GOOGLE AUTH & PUSH CONFIG ---
GOOGLE_CLIENT_ID = "358028813931-rfm09f6unenammmktaa6hq2j463ti61l.apps.googleusercontent.com"
# VAPID Keys for Browser Notifications (Standard generated for your domain)
VAPID_PUBLIC_KEY = "BPQbg5-FtLPk7TaGCq9d3EDoJq9JSuVQfsertBjXV14ZLYJ4Aq7yTMWoKTao5-kyJVYLFkm-_K2PzGgPTjUGbSg"
VAPID_PRIVATE_KEY = "Ca70x7pumEbdOC-y6cvZ_Xnj-hU4hh5KSP57V_S8cio"
VAPID_CLAIMS = {"sub": "mailto:pranavchandansinha@gmail.com"}

from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from PIL import Image
from passlib.context import CryptContext

# --- CONFIGURATION (Hardcoded) ---
DB_DSN = "postgres://avnadmin:AVNS_d9GncXE-Fge9t5p3XlY@pg-7cbbad8-tanyasinghagrawal-62c1.j.aivencloud.com:26734/defaultdb?sslmode=require"
WP_SITE_URL = "pranavcea.wordpress.com"
HOME_PAGE_URL = "https://www.pranavblog.online"
APP_DOMAIN = "https://www.pranavblog.online"
MAX_CACHE_SIZE_MB = 300
MAX_CACHE_SIZE_BYTES = MAX_CACHE_SIZE_MB * 1024 * 1024
NEON_ANALYTICS_DSN = "postgresql://neondb_owner:npg_ikjvtSpqJ4l0@ep-dry-night-a1znu5d8-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"

# Logger setup
# Logger setup
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Password Hashing Setup
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# --- NEW: GEMINI AI & TELEGRAM CONFIG ---
# --- NEW: GEMINI AI & TELEGRAM CONFIG ---
import os

# Render ke Environment Variable se comma-separated keys load hongi
raw_gemini_keys = os.getenv("GEMINI_API_KEYS", "")
GEMINI_KEYS = [k.strip() for k in raw_gemini_keys.split(",") if k.strip()]

if not GEMINI_KEYS:
    logger.warning("⚠️ Koi bhi Gemini API Key load nahi hui! Render me 'GEMINI_API_KEYS' env check karo.")
else:
    logger.info(f"✅ Successfully loaded {len(GEMINI_KEYS)} Gemini API keys from Environment.")
TELEGRAM_BOT_TOKEN = "7934938917:AAGJ_Ywbg2IUT2o0mxeiVc-3eZxT-nTi2rA"
TELEGRAM_CHAT_ID = "6796088344"

async def send_telegram_error(error_msg: str):
    """Telegram bot se error message bhejne ke liye."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": f"⚠️ Server Alert:\n\n{error_msg}"}
    try:
        async with httpx.AsyncClient() as client:
            await client.post(url, json=payload, timeout=5.0)
    except Exception as e:
        logger.error(f"Telegram alert fail ho gaya: {e}")

async def generate_seo_description(html_content: str, wp_slug: str = "Unknown") -> Optional[str]:
    """Gemini AI se SEO description generate karna (Random Key Fallback)."""
    
    soup = BeautifulSoup(html_content, 'html.parser')
    clean_text = soup.get_text(separator=" ", strip=True)
    
    prompt = f"""You are a world-class SEO expert and copywriter. Read the following complete blog text and generate a highly engaging, click-worthy meta description.

    CRITICAL RULES:
    1. Output ONLY a valid JSON object. Absolutely NO conversational text like "Here is the JSON".
    2. DO NOT wrap the JSON in markdown blocks (no ```json ... ```). Just the raw {{...}} object.
    3. The description MUST be completely natural, grammatically perfect, and compelling to drive click-through rates (CTR).
    4. Keep the description length between 130 and 155 characters naturally. DO NOT cut off sentences mid-way.
    5. Summarize the absolute core value or main hook of the article.
    6. DO NOT use double quotes inside the description string. Use single quotes if necessary.

    EXPECTED OUTPUT FORMAT:
    {{
        "seo_description": "Discover the latest insights on how long-duration energy storage systems are replacing diesel generators for captive power generation."
    }}

    Blog Text:
    {clean_text}
    """

    models_to_try = ["gemini-3-flash-preview", "gemini-2.5-flash"]

    for model in models_to_try:
        logger.info(f"🧠 Attempting SEO generation with model: {model} for '{wp_slug}'")
        
        # Keys ko randomly shuffle karte hain taaki har baar random order bane
        available_keys = GEMINI_KEYS.copy()
        random.shuffle(available_keys)
        
        for api_key in available_keys:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"}
            }
            
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(url, json=payload, timeout=20.0)
                    
                    if resp.status_code == 200:
                        data = resp.json()
                        raw_ai_text = data['candidates'][0]['content']['parts'][0]['text'].strip()
                        
                        json_match = re.search(r'\{.*\}', raw_ai_text, re.DOTALL)
                        clean_json_str = json_match.group(0) if json_match else raw_ai_text
                        
                        try:
                            parsed_json = json.loads(clean_json_str)
                            description = parsed_json.get("seo_description", "").strip()
                            
                            if len(description) >= 40:
                                return description 
                            else:
                                logger.warning(f"⚠️ Description too short for {wp_slug}. Retrying with next random key...")
                        except json.JSONDecodeError as e:
                            logger.error(f"❌ JSON Parse Error for {wp_slug}: {e}. AI Output was: {clean_json_str}")
                    else:
                        logger.warning(f"Status: {resp.status_code}, Resp: {resp.text}. Switching to next random key...")
                        
            except Exception as e:
                logger.warning(f"API request failed on {model}. Error: {e}. Switching to next random key...")

    await send_telegram_error(f"All random Gemini API Keys & Models failed while generating SEO Title for {wp_slug}!")
    return None

async def generate_seo_title(html_content: str, wp_slug: str = "Unknown") -> Optional[str]:
    """Gemini AI se sirf SEO Title generate karna (High-Quality, JSON, < 60 chars)."""
    
    soup = BeautifulSoup(html_content, 'html.parser')
    clean_text = soup.get_text(separator=" ", strip=True)
    
    # HIGH-QUALITY SYSTEM PROMPT FOR TITLE (Strict JSON output)
    prompt = f"""You are a world-class SEO expert. Read the following complete blog text and generate a highly engaging, click-worthy meta title.

    CRITICAL RULES:
    1. Output ONLY a valid JSON object. Absolutely NO conversational text.
    2. DO NOT wrap the JSON in markdown blocks (no ```json ... ```). Just the raw {{...}} object.
    3. The title MUST be extremely relevant to what users search on Google for this topic.
    4. Keep the title length strictly UNDER 60 characters so it doesn't get cut off on Google.
    5. DO NOT use double quotes inside the string. Use single quotes if necessary.

    EXPECTED OUTPUT FORMAT:
    {{
        "seo_title": "Top Energy Storage Solutions Replacing Diesel in 2026"
    }}

    Blog Text:
    {clean_text}
    """

    models_to_try = ["gemini-3-flash-preview", "gemini-2.5-flash"]

    for model in models_to_try:
        logger.info(f"🧠 Attempting SEO Title generation with model: {model} for '{wp_slug}'")
        
        # Ye raha Naya aur Safe Logic (Same as your other functions)
        available_keys = GEMINI_KEYS.copy()
        random.shuffle(available_keys)
        
        for api_key in available_keys:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.1,
                    "responseMimeType": "application/json"
                }
            }
            
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(url, json=payload, timeout=20.0)
                    
                    if resp.status_code == 200:
                        data = resp.json()
                        raw_ai_text = data['candidates'][0]['content']['parts'][0]['text'].strip()
                        
                        json_match = re.search(r'\{.*\}', raw_ai_text, re.DOTALL)
                        clean_json_str = json_match.group(0) if json_match else raw_ai_text
                        
                        try:
                            parsed_json = json.loads(clean_json_str)
                            title = parsed_json.get("seo_title", "").strip()
                            
                            if title:
                                return title
                        except json.JSONDecodeError as e:
                            logger.error(f"❌ JSON Parse Error for Title {wp_slug}: {e}. AI Output was: {clean_json_str}")
                            
                    else:
                        logger.warning(f"Status: {resp.status_code}, Resp: {resp.text}. Trying next random key...")
                        
            except Exception as e:
                logger.warning(f"API request failed on {model}. Error: {e}. Trying next random key...")

    await send_telegram_error(f"All random Gemini API Keys & Models failed while generating SEO Title for {wp_slug}!")
    return None

# --- SEARCH EMBEDDING & RESULT CACHE (30 DAYS RAM + OPTIONAL REDIS) ---
EMBEDDING_CACHE_TTL = 30 * 24 * 60 * 60  # 30 Days in seconds
MAX_EMBEDDING_CACHE_ITEMS = 10000        # RAM safety cap (~60MB max)
SEARCH_RESULT_CACHE_TTL = 600            # 10 Minutes RAM cache for mass search
MAX_SEARCH_RESULT_CACHE_ITEMS = 1000

# norm_query -> {"vec": List[float], "expires": float}
QUERY_EMBEDDING_CACHE: Dict[str, dict] = {}
# norm_query -> {"results": List[dict], "expires": float}
SEARCH_RESULT_CACHE: Dict[str, dict] = {}

redis_client = None

async def init_redis():
    """Optional Redis connection (agar REDIS_URL env me diya ho toh)."""
    global redis_client
    redis_url = os.getenv("REDIS_URL", "").strip()
    if not redis_url:
        logger.info("ℹ️ REDIS_URL not set. Using Server RAM Cache (30-day TTL) for search embeddings.")
        return
    try:
        import redis.asyncio as aioredis
        redis_client = aioredis.from_url(redis_url, decode_responses=True)
        await redis_client.ping()
        logger.info("✅ Redis Connected Successfully for Search Embedding Cache!")
    except Exception as e:
        logger.warning(f"⚠️ Redis init failed ({e}). Falling back to Server RAM Cache.")
        redis_client = None

def _normalize_search_key(text: str) -> str:
    return re.sub(r'\s+', ' ', text.strip().lower())

def _save_embedding_to_ram(norm_key: str, vector: List[float]):
    now = time.time()
    # Agar cache limit cross ho jaye toh expired ya purani entries clean karo
    if len(QUERY_EMBEDDING_CACHE) >= MAX_EMBEDDING_CACHE_ITEMS:
        expired_keys = [k for k, v in QUERY_EMBEDDING_CACHE.items() if v["expires"] <= now]
        for k in expired_keys:
            QUERY_EMBEDDING_CACHE.pop(k, None)
        if len(QUERY_EMBEDDING_CACHE) >= MAX_EMBEDDING_CACHE_ITEMS:
            # Sabse purani 20% entries hata do
            oldest_keys = sorted(QUERY_EMBEDDING_CACHE.keys(), key=lambda k: QUERY_EMBEDDING_CACHE[k]["expires"])
            for k in oldest_keys[:int(MAX_EMBEDDING_CACHE_ITEMS * 0.2)]:
                QUERY_EMBEDDING_CACHE.pop(k, None)

    QUERY_EMBEDDING_CACHE[norm_key] = {
        "vec": vector,
        "expires": now + EMBEDDING_CACHE_TTL
    }

async def get_query_embedding(query_text: str, use_cache: bool = True) -> Optional[List[float]]:
    """
    Search query ko embedding me convert karta hai.
    Order: Server RAM (30d) -> Redis (30d) -> Gemini API.
    """
    norm_key = _normalize_search_key(query_text)
    redis_key = f"emb_v2:{hashlib.md5(norm_key.encode('utf-8')).hexdigest()}"
    now = time.time()

    if use_cache:
        # 1. Check Server RAM Cache
        cached = QUERY_EMBEDDING_CACHE.get(norm_key)
        if cached:
            if cached["expires"] > now:
                return cached["vec"]
            else:
                QUERY_EMBEDDING_CACHE.pop(norm_key, None)

        # 2. Check Redis Cache (agar available hai)
        if redis_client:
            try:
                redis_val = await redis_client.get(redis_key)
                if redis_val:
                    vec = json.loads(redis_val)
                    _save_embedding_to_ram(norm_key, vec)
                    return vec
            except Exception as re_err:
                logger.warning(f"Redis read error: {re_err}")

    # 3. Call Gemini Embedding API
    url_template = "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-2:embedContent?key={api_key}"
    payload = {
        "model": "models/gemini-embedding-2",
        "content": {"parts": [{"text": query_text}]},
        "outputDimensionality": 768
    }
    available_keys = GEMINI_KEYS.copy()
    random.shuffle(available_keys)

    for api_key in available_keys:
        url = url_template.format(api_key=api_key)
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(url, json=payload, timeout=10.0)
                if resp.status_code == 200:
                    data = resp.json()
                    if "embedding" in data:
                        vec = data["embedding"]["values"]
                        if use_cache:
                            _save_embedding_to_ram(norm_key, vec)
                            if redis_client:
                                try:
                                    await redis_client.set(redis_key, json.dumps(vec), ex=EMBEDDING_CACHE_TTL)
                                except Exception as re_err:
                                    logger.warning(f"Redis write error: {re_err}")
                        return vec
                else:
                    logger.error(f"Search API Error {resp.status_code}: {resp.text}")
        except Exception as e:
            logger.error(f"Search Query Embedding Error: {e}")
            continue

    await send_telegram_error(f"All Gemini Keys failed during Search Embedding generation!")
    return None
async def background_update_seo_data(wp_slug: str, html_content: str, needs_title: bool, needs_desc: bool):
    """Gemini AI se sirf SEO Title generate karna (Random Key Fallback)."""
    
    soup = BeautifulSoup(html_content, 'html.parser')
    clean_text = soup.get_text(separator=" ", strip=True)
    
    prompt = f"""You are a world-class SEO expert. Read the following complete blog text and generate a highly engaging, click-worthy meta title.

    CRITICAL RULES:
    1. Output ONLY a valid JSON object. Absolutely NO conversational text.
    2. DO NOT wrap the JSON in markdown blocks (no ```json ... ```). Just the raw {{...}} object.
    3. The title MUST be extremely relevant to what users search on Google for this topic.
    4. Keep the title length strictly UNDER 60 characters so it doesn't get cut off on Google.
    5. DO NOT use double quotes inside the string. Use single quotes if necessary.

    EXPECTED OUTPUT FORMAT:
    {{
        "seo_title": "Top Energy Storage Solutions Replacing Diesel in 2026"
    }}

    Blog Text:
    {clean_text}
    """

    models_to_try = ["gemini-3-flash-preview", "gemini-2.5-flash"]

    for model in models_to_try:
        logger.info(f"🧠 Attempting SEO Title generation with model: {model} for '{wp_slug}'")
        
        available_keys = GEMINI_KEYS.copy()
        random.shuffle(available_keys)
        
        for api_key in available_keys:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"}
            }
            
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(url, json=payload, timeout=20.0)
                    
                    if resp.status_code == 200:
                        data = resp.json()
                        raw_ai_text = data['candidates'][0]['content']['parts'][0]['text'].strip()
                        
                        json_match = re.search(r'\{.*\}', raw_ai_text, re.DOTALL)
                        clean_json_str = json_match.group(0) if json_match else raw_ai_text
                        
                        try:
                            parsed_json = json.loads(clean_json_str)
                            title = parsed_json.get("seo_title", "").strip()
                            if title:
                                return title
                        except json.JSONDecodeError as e:
                            logger.error(f"❌ JSON Parse Error for Title {wp_slug}: {e}. AI Output was: {clean_json_str}")
                    else:
                        logger.warning(f"Status: {resp.status_code}, Resp: {resp.text}. Trying next random key...")
                        
            except Exception as e:
                logger.warning(f"API request failed on {model}. Error: {e}. Trying next random key...")
            
    await send_telegram_error(f"All random Gemini API Keys & Models failed while generating SEO Title for {wp_slug}!")
    return None

async def background_update_seo_data(wp_slug: str, html_content: str, needs_title: bool, needs_desc: bool):
    """Background process jo missing SEO Title aur Description separately generate karke DB me save karega."""
    seo_title = None
    seo_desc = None
    
    # Alag-alag AI call karke generate karenge
    if needs_title:
        seo_title = await generate_seo_title(html_content, wp_slug)
    if needs_desc:
        seo_desc = await generate_seo_description(html_content, wp_slug)

    try:
        async with db_pool.acquire() as conn:
            if seo_title:
                if wp_slug in ARTICLE_CACHE:
                    ARTICLE_CACHE[wp_slug]['seo_title'] = seo_title
                await conn.execute("UPDATE articles SET seo_title = $1 WHERE wp_slug = $2", seo_title, wp_slug)
                
            if seo_desc:
                if wp_slug in ARTICLE_CACHE:
                    ARTICLE_CACHE[wp_slug]['seo_description'] = seo_desc
                await conn.execute("UPDATE articles SET seo_description = $1 WHERE wp_slug = $2", seo_desc, wp_slug)
    except Exception as e:
        logger.error(f"Failed to save background SEO data for {wp_slug}: {e}")


async def generate_ai_content(clean_text: str, title: str, query_type: str) -> Optional[str]:
    """AI Summary ya Facts generate karega using gemini-3.5-flash-lite"""
    system_prompt = f"""You are an engaging, helpful AI assistant on Pranav's Blog. 
Your task is to answer the user's questions strictly based on the following article.
Be attractive in your formatting (use bullet points, bold text). Do NOT write very long responses. Keep it concise, energetic, short, and to the point.
Article Title: {title}
Article Content: {clean_text[:150000]}
"""
    query = "summarize this article" if query_type == "summary" else "explain all important facts of this article"
    
    available_keys = GEMINI_KEYS.copy()
    random.shuffle(available_keys)
    
    for api_key in available_keys:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={api_key}"
        payload = {
            "systemInstruction": {"role": "system", "parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": query}]}],
            "generationConfig": {"temperature": 1.0}
        }
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(url, json=payload, timeout=20.0)
                if resp.status_code == 200:
                    data = resp.json()
                    if "candidates" in data:
                        return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            logger.warning(f"AI Content ({query_type}) failed. Trying next key...")
    return None

def generate_typed_chunks(title: str, desc: str, summary: str, facts: str, html_content: str, full_clean_text: str):
    """Article se typed chunks nikalta hai weights lagane ke liye."""
    chunks = []
    
    # 1. Title & Description
    if title: chunks.append((f"Title: {title}", "title"))
    if desc: chunks.append((f"Description: {desc}", "description"))
    
    # 2. AI Summary & Facts
    if summary: chunks.append((f"Summary: {summary}", "summary"))
    if facts: chunks.append((f"Important Facts: {facts}", "facts"))
    
    # 3. Overall Full Text
    if full_clean_text: chunks.append((full_clean_text, "full"))
    
    # 4. Topics (h2) and Subtopics (h3, h4, p)
    soup = BeautifulSoup(html_content, 'html.parser')
    current_text = ""
    current_type = "topic" # Default
    
    for tag in soup.find_all(['h2', 'h3', 'h4', 'p', 'li']):
        text = tag.get_text(separator=" ", strip=True)
        if not text: continue
            
        if tag.name == 'h2':
            if current_text and len(current_text) > 150:
                chunks.append((current_text.strip(), current_type))
            current_text = f"Topic ({text}): "
            current_type = "topic"
        elif tag.name in ['h3', 'h4']:
            if current_text and len(current_text) > 150:
                chunks.append((current_text.strip(), current_type))
            current_text = f"Subtopic ({text}): "
            current_type = "subtopic"
        else:
            current_text += f"{text} "
            if len(current_text) > 800 and (current_text.endswith('. ') or current_text.endswith('! ')):
                chunks.append((current_text.strip(), current_type))
                current_text = ""
                
    if current_text.strip():
        chunks.append((current_text.strip(), current_type))
        
    return chunks


async def background_process_new_article_ai(wp_slug: str, html_content: str, raw_title: str):
    """Pura processing karega: SEO -> AI Content -> Vectors. Tab ja kar Live karega."""
    logger.info(f"⏳ Starting FULL AI pipeline for: {wp_slug}")
    
    soup = BeautifulSoup(html_content, 'html.parser')
    for img in soup.find_all('img'): img.decompose()
    clean_text = soup.get_text(separator=" ", strip=True)
    
    if len(clean_text) < 50:
        await send_telegram_error(f"⚠️ Article too short, processing skipped: {wp_slug}")
        return False
        
    try:
        # 1. Generate SEO
        seo_title = await generate_seo_title(html_content, wp_slug) or raw_title
        seo_desc = await generate_seo_description(html_content, wp_slug) or ""
        
        # 2. Generate AI Content (Summary & Facts)
        summary = await generate_ai_content(clean_text, seo_title, "summary") or ""
        facts = await generate_ai_content(clean_text, seo_title, "facts") or ""
        
        async with db_pool.acquire() as conn:
            # Update DB with Generated Text Content + Weighted Clean Search Vector
            await conn.execute("""
                UPDATE articles 
                SET seo_title = $1, seo_description = $2, ai_summary = $3, ai_facts = $4,
                    search_vector =
                        setweight(to_tsvector('english', COALESCE(title, '') || ' ' || COALESCE($1, '')), 'A') ||
                        setweight(to_tsvector('english', COALESCE($2, '')), 'B') ||
                        setweight(to_tsvector('english', COALESCE($6, '')), 'C')
                WHERE wp_slug = $5
            """, seo_title, seo_desc, summary, facts, wp_slug, clean_text)

            # 3. Generate Typed Chunks & Vectors
            chunks = generate_typed_chunks(seo_title, seo_desc, summary, facts, html_content, clean_text)
            
            await conn.execute("DELETE FROM article_vectors WHERE wp_slug = $1", wp_slug)
            
            successful_chunks = 0
            for index, (chunk_text, chunk_type) in enumerate(chunks):
                try:
                    vector = await get_query_embedding(chunk_text, use_cache=False)                    
                    if vector:
                        await conn.execute("""
                            INSERT INTO article_vectors (wp_slug, chunk_index, chunk_type, embedding) 
                            VALUES ($1, $2, $3, $4)
                        """, wp_slug, index, chunk_type, str(vector))
                        successful_chunks += 1
                except Exception as ve:
                    logger.warning(f"Vector failed for chunk {index} of {wp_slug}: {ve}")
                    
            if successful_chunks == 0:
                raise Exception("Failed to generate any vectors!")
                
            # 4. GO LIVE: Add to Cache only after everything is successful!
            row = await conn.fetchrow("SELECT featured_hash FROM articles WHERE wp_slug = $1", wp_slug)
            ARTICLE_CACHE[wp_slug] = {
                "title": raw_title, 
                "content_html": html_content,
                "featured_hash": row['featured_hash'] if row else None,
                "seo_title": seo_title, 
                "seo_description": seo_desc,
                "ai_summary": summary,
                "ai_facts": facts,
                "access_count": 0,
                "last_accessed": time.time()
            }
            
            # --- NEW: Update Recommendation Map for this new article ---
            # --- NEW: Update Recommendation Map for this new article ---
            
            await build_and_cache_recommendation_map()
            await build_static_homepage()
            SEARCH_RESULT_CACHE.clear()
            logger.info(f"✅ Pipeline complete. {wp_slug} is now LIVE with {successful_chunks} chunks!")            
            # --- NEW: SEND BROWSER NOTIFICATIONS ---
            # --- NEW: SEND BROWSER NOTIFICATIONS ---
            try:
                subs = await conn.fetch("SELECT endpoint, p256dh, auth FROM push_subscriptions")
                
                # NAYA LOG: Check karega kitne subscribers DB me hain
                logger.info(f"📣 Found {len(subs)} subscribers. Preparing to send Push Notifications...")
                
                if len(subs) > 0:
                    payload = json.dumps({
                        "title": seo_title,
                        "body": seo_desc[:120] + "...",
                        "url": f"/{wp_slug}",
                        "icon": "/author.webp"
                    })
                    for sub in subs:
                        try:
                            sub_info = {"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}}
                            await asyncio.to_thread(
                                webpush,
                                subscription_info=sub_info,
                                data=payload,
                                vapid_private_key=VAPID_PRIVATE_KEY,
                                vapid_claims=VAPID_CLAIMS
                            )
                        except WebPushException as ex:                       
                            if ex.response and ex.response.status_code in [404, 410]:
                                await conn.execute("DELETE FROM push_subscriptions WHERE endpoint = $1", sub["endpoint"])
                                
                    # NAYA LOG: Success message
                    logger.info("✅ Push Notifications Sent Successfully!")
                    
            except Exception as e:
                logger.error(f"❌ Notification Error for {wp_slug}: {e}")                
            return True            
    except Exception as e:
        error_msg = f"❌ Pipeline Crashed for {wp_slug}:\nError: {str(e)}"
        logger.error(error_msg)
        await send_telegram_error(error_msg)
        return False

# --- GLOBAL IN-MEMORY CACHE ---
# --- GLOBAL IN-MEMORY CACHE ---
# Track total size of images in RAM
# --- GLOBAL IN-MEMORY CACHE ---
# Track total size of images in RAM
CACHE_STATE = {"current_size": 0}

# Mappings: short_slug -> original_url
URL_MAP_CACHE: Dict[str, str] = {}

# Articles Cache: wp_slug -> { title, content_html, featured_hash, access_count, last_accessed }
ARTICLE_CACHE: Dict[str, dict] = {}

# Drafts Cache (Unverified Preview Posts): wp_slug -> { title, content_html, featured_hash, ... }
DRAFT_CACHE: Dict[str, dict] = {}
# Images Cache: image_hash -> { bytes, size, access_count, last_accessed }
IMAGE_CACHE: Dict[str, dict] = {}

# --- NEW: RECOMMENDATION MAP CACHE ---
RECOMMENDATION_MAP: Dict[str, list] = {} # wp_slug -> [top_3_slugs]
DUPLICATE_SLUGS: set = set() # Duplicate articles ko hide karne ke liye

db_pool: asyncpg.Pool = None
# --- ANALYTICS GLOBALS ---
neon_pool: asyncpg.Pool = None
ANALYTICS_QUEUE = []
IP_GEO_CACHE: Dict[str, dict] = {} # ip -> {"city": "...", "country": "..."}
INDEX_CACHE_BLOGS: Dict[str, int] = {} # slug -> db_id
INDEX_CACHE_REFS: Dict[str, int] = {} # referrer -> db_id

# --- DATA MODELS ---

# --- DATA MODELS ---
class UserSignup(BaseModel):
    username: str
    password: str

class AddPost(BaseModel):
    slug: str
    original_url: str

class TrackData(BaseModel):
    slug: str
    referrer: str
    user_id: str
    visit_count: int

# --- NAYE ADMIN MODELS ---
# --- NAYE ADMIN MODELS ---
class AdminLogin(BaseModel):
    username: str
    password: str

# Naye Broadcast Models
class BroadcastDataReq(BaseModel):
    username: str
    password: str

class BroadcastSendReq(BaseModel):
    username: str
    password: str
    wp_slug: str

class SearchRequest(BaseModel):
    query: str
class AdminAddManualPost(BaseModel):
    username: str
    password: str
    url: str
    is_old_post: bool

class AdminVerifyPost(BaseModel):
    username: str
    password: str
    wp_slug: str
    totp_code: str  # Google Authenticator se 6-digit code

class EditorSavePost(BaseModel):
    username: str
    password: str
    title: str
    content_html: str
    featured_hash: Optional[str] = None
    wp_slug: Optional[str] = None
class AdminDeletePost(BaseModel):
    username: str
    password: str
    wp_slug: str

class UpdateSEOData(BaseModel):
    wp_slug: str
    seo_title: str
    seo_description: str
    username: str
    password: str

class BlogContentReq(BaseModel):
    wp_slug: str
    username: str
    password: str


# --- NAYA CONTACT FORM MODEL ---
# --- NAYA CONTACT FORM MODEL ---
class ContactMessage(BaseModel):
    name: str
    email: str
    subject: str
    message: str

# --- CONTENT, CATEGORY & PRICING MANAGER MODELS ---
class ContentAuthReq(BaseModel):
    username: str
    password: str

class CreateCategoryReq(BaseModel):
    username: str
    password: str
    name: str
    parent_id: Optional[int] = None
    threshold: float = 58.0

class DeleteCategoryReq(BaseModel):
    username: str
    password: str
    category_id: int

class ToggleArticleCategoryReq(BaseModel):
    username: str
    password: str
    wp_slug: str
    category_id: int
    assign: bool

class BulkAssignCategoryReq(BaseModel):
    username: str
    password: str
    category_id: int
    wp_slugs: List[str]

class UpdateArticleMonetizationReq(BaseModel):
    username: str
    password: str
    wp_slug: str
    is_premium: bool
    price: float
    category_ids: List[int]
# --- CACHE MANAGEMENT ---


def update_cache_metrics(item_dict: dict):
    """Updates access count and timestamp for cache eviction tracking."""
    item_dict['access_count'] += 1
    item_dict['last_accessed'] = time.time()

def enforce_cache_limit():
    """Evicts least used images if cache exceeds 300 MB."""
    global CACHE_STATE, IMAGE_CACHE
    if CACHE_STATE["current_size"] <= MAX_CACHE_SIZE_BYTES:
        return

    logger.warning(f"Cache limit exceeded ({CACHE_STATE['current_size'] / (1024*1024):.2f} MB). Evicting old data...")
    
    # Sort images by (access_count ascending, last_accessed ascending)
    sorted_images = sorted(
        IMAGE_CACHE.items(), 
        key=lambda item: (item[1]['access_count'], item[1]['last_accessed'])
    )
    
    # Delete until we are down to 80% of max capacity (leave breathing room)
    target_size = MAX_CACHE_SIZE_BYTES * 0.8
    for img_hash, img_data in sorted_images:
        if CACHE_STATE["current_size"] <= target_size:
            break
        
        CACHE_STATE["current_size"] -= img_data["size"]
        del IMAGE_CACHE[img_hash]
        
    logger.info(f"Cache cleanup complete. New size: {CACHE_STATE['current_size'] / (1024*1024):.2f} MB")

def add_image_to_cache(img_hash: str, img_bytes: bytes):
    size = sys.getsizeof(img_bytes)
    # If already in cache, adjust size differential
    if img_hash in IMAGE_CACHE:
        CACHE_STATE["current_size"] -= IMAGE_CACHE[img_hash]["size"]
        
    IMAGE_CACHE[img_hash] = {
        "bytes": img_bytes,
        "size": size,
        "access_count": 0,
        "last_accessed": time.time()
    }
    CACHE_STATE["current_size"] += size
    enforce_cache_limit()

# --- DATABASE SETUP ---

async def init_db():
    """Create all necessary tables, including new ones for Articles and Images."""
    global db_pool
    try:
        db_pool = await asyncpg.create_pool(DB_DSN, min_size=2, max_size=15)        
        async with db_pool.acquire() as conn:
            # Users
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL
                );
            """)
            # URLs
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS url_mappings (
                    short_slug TEXT PRIMARY KEY,
                    original_url TEXT NOT NULL,
                    wp_slug TEXT NOT NULL
                );
            """)
            # Compressed Images
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS images (
                    image_hash TEXT PRIMARY KEY,
                    image_data BYTEA NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            # Contact Form Messages Table (NAYA ADD KIYA HAI)
            # Contact Form Messages Table (NAYA ADD KIYA HAI)
            # Contact Form Messages Table (NAYA ADD KIYA HAI)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS contact_messages (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    subject TEXT,
                    message TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # --- NEW: RAZORPAY PAYMENTS TABLE ---
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS payments (
                    order_id TEXT PRIMARY KEY,
                    payment_id TEXT,
                    plan_name TEXT,
                    amount INTEGER NOT NULL,
                    status TEXT DEFAULT 'created',
                    signature TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            # --- NEW: SUBSCRIBERS & PUSH NOTIFICATIONS ---
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS subscribers (
                    email TEXT PRIMARY KEY,
                    name TEXT,
                    picture TEXT,
                    subscribed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS push_subscriptions (
                    id SERIAL PRIMARY KEY,
                    email TEXT REFERENCES subscribers(email) ON DELETE CASCADE,
                    endpoint TEXT UNIQUE,
                    p256dh TEXT,
                    auth TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # Pre-rendered Articles
            # Pre-rendered Articles
            # Pre-rendered Articles
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS articles (
                    wp_slug TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    content_html TEXT NOT NULL,
                    featured_hash TEXT,
                    seo_description TEXT,
                    seo_title TEXT,
                    ai_summary TEXT, 
                    ai_facts TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            # Purani tables ke liye columns dynamically add karna (taaki error na aaye)
            # Purani tables ke liye columns dynamically add karna (taaki error na aaye)
            for col in ['seo_description', 'seo_title', 'ai_summary', 'ai_facts']:
                try:
                    await conn.execute(f"ALTER TABLE articles ADD COLUMN {col} TEXT;")
                except asyncpg.exceptions.DuplicateColumnError:
                    pass
            
            # --- NEW: Setup Vector Extension & Table for Search ---
            # --- NEW: Setup Vector Extension & Table for Search ---
            try:
                await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            except Exception:
                pass # Ignored if no permission or already exists

            # --- NEW: Setup Trigram Extension for Fuzzy/Typo Search ---
            try:
                await conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
            except Exception as e:
                logger.warning(f"pg_trgm extension creation skipped/failed: {e}")
                
            
            
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS article_vectors (
                    id SERIAL PRIMARY KEY,
                    wp_slug TEXT REFERENCES articles(wp_slug) ON DELETE CASCADE,
                    chunk_index INTEGER,
                    chunk_type TEXT,
                    chunk_text TEXT,
                    embedding vector(768),
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(wp_slug, chunk_index)
                );
            """)
            
            # --- NEW: Recommendations Map Table ---
            # --- NEW: Recommendations Map Table ---
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS article_recommendations (
                    wp_slug TEXT PRIMARY KEY,
                    recommended_slugs TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # --- NEW: Article Monetization Columns (Premium & Price) ---
            await conn.execute("ALTER TABLE articles ADD COLUMN IF NOT EXISTS is_premium BOOLEAN DEFAULT FALSE;")
            await conn.execute("ALTER TABLE articles ADD COLUMN IF NOT EXISTS price NUMERIC(10, 2) DEFAULT 0.0;")

            # --- NEW: Categories & Subcategories Table (with Vector Embedding) ---
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS categories (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    parent_id INTEGER REFERENCES categories(id) ON DELETE CASCADE,
                    embedding vector(768),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # --- NEW: Many-to-Many Article <-> Category Mapping Table ---
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS article_categories (
                    wp_slug TEXT REFERENCES articles(wp_slug) ON DELETE CASCADE,
                    category_id INTEGER REFERENCES categories(id) ON DELETE CASCADE,
                    match_score REAL DEFAULT 0.0,
                    is_manual BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (wp_slug, category_id)
                );
            """)
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_article_categories_cat ON article_categories (category_id);")           
            # Purani table me chunk_type add karne ka fail-safe            
            # Purani table me chunk_type add karne ka fail-safe            
            try:
                await conn.execute("ALTER TABLE article_vectors ADD COLUMN chunk_type TEXT DEFAULT 'full';")
            except Exception:
                pass

            # --- MASS SEARCH OPTIMIZATION: Pre-computed Clean Search Vector & Indexes ---
            try:
                await conn.execute("ALTER TABLE articles ADD COLUMN IF NOT EXISTS search_vector tsvector;")
                # Purane articles ke liye HTML strip karke weighted tsvector backfill karna
                await conn.execute("""
                    UPDATE articles
                    SET search_vector =
                        setweight(to_tsvector('english', COALESCE(title, '') || ' ' || COALESCE(seo_title, '')), 'A') ||
                        setweight(to_tsvector('english', COALESCE(seo_description, '')), 'B') ||
                        setweight(to_tsvector('english', regexp_replace(COALESCE(content_html, ''), '<[^>]+>', ' ', 'g')), 'C')
                    WHERE search_vector IS NULL;
                """)
                await conn.execute("CREATE INDEX IF NOT EXISTS idx_articles_search_vector ON articles USING GIN (search_vector);")
                await conn.execute("CREATE INDEX IF NOT EXISTS idx_article_vectors_slug ON article_vectors (wp_slug);")
            except Exception as idx_err:
                logger.warning(f"FTS index/column setup warning: {idx_err}")

            try:
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_articles_title_trgm
                    ON articles USING GIN ((COALESCE(title, '') || ' ' || COALESCE(seo_title, '') || ' ' || COALESCE(seo_description, '')) gin_trgm_ops);
                """)
            except Exception as trgm_err:
                logger.warning(f"Trigram index skipped: {trgm_err}")

            try:
                await conn.execute("CREATE INDEX IF NOT EXISTS idx_article_vectors_hnsw ON article_vectors USING hnsw (embedding vector_cosine_ops);")
            except Exception as vec_err:
                logger.warning(f"HNSW vector index skipped: {vec_err}")

        logger.info("Database schemas verified successfully.")    
    except Exception as e:
        logger.error(f"DB Init Error: {e}")

# --- IMAGE PROCESSING (WebP < 50KB) ---

# --- IMAGE PROCESSING (WebP < 50KB) ---

def process_image_to_webp(image_bytes: bytes) -> bytes:
    """Robust Image Compressor: Handles transparency, SVGs, and prevents crashes."""
    try:
        # SVG images ko compress nahi kiya ja sakta, unhe as-is chhod do
        if image_bytes.strip().startswith(b'<svg') or image_bytes.strip().startswith(b'<?xml'):
            return image_bytes

        img = Image.open(io.BytesIO(image_bytes))
        
        # Proper Transparency Fix: Replace transparent bg with White (instead of black)
        if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
            alpha = img.convert('RGBA').split()[-1]
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img.convert('RGBA'), mask=alpha)
            img = bg
        else:
            img = img.convert("RGB")
            
        # Lighthouse Fix: Reduced width to 600 for mobile optimization
        max_width = 600
        if img.width > max_width:
            ratio = max_width / float(img.width)
            new_height = int((float(img.height) * float(ratio)))
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
        
        quality = 85
        output = io.BytesIO()
        
        while True:
            output.seek(0)
            output.truncate(0)
            img.save(output, format="WEBP", quality=quality, method=6)
            size_kb = len(output.getvalue()) / 1024
            
            if size_kb <= 48 or quality <= 10:
                break
            
            quality -= 10
            if quality < 30:
                img = img.resize((int(img.width * 0.8), int(img.height * 0.8)), Image.Resampling.LANCZOS)
                
        return output.getvalue()
    except Exception as e:
        logger.warning(f"Image compression skipped (format unsupported/SVG/Corrupt): {e}")
        return image_bytes # Agar koi bhi error aaye toh original image bhej do (image tooti hui nahi dikhegi)
async def download_and_process_image(url: str, client: httpx.AsyncClient) -> Optional[Tuple[str, bytes]]:
    """Downloads an image, compresses it, and generates a unique hash."""
    if not url or url.startswith("data:"):
        return None
    try:
        resp = await client.get(url, timeout=10.0)
        if resp.status_code == 200:
            processed_bytes = await asyncio.to_thread(process_image_to_webp, resp.content)
            img_hash = hashlib.md5(processed_bytes).hexdigest()
            return img_hash, processed_bytes
    except Exception as e:
        logger.error(f"Failed to download/process image {url}: {e}")
    return None

# --- WORDPRESS SCRAPING & HTML PARSING ---

async def scrape_and_save_article(wp_slug: str, client: httpx.AsyncClient) -> bool:
    """Fetches WP article, processes all images, saves HTML to DB."""
    api_url = f"https://public-api.wordpress.com/rest/v1.1/sites/{WP_SITE_URL}/posts/slug:{wp_slug}"
    try:
        resp = await client.get(api_url, timeout=15.0)
        if resp.status_code != 200:
            return False
            
        data = resp.json()
        title = data.get('title', 'To The Point')
        raw_content = data.get('content', '')
        featured_image_url = data.get('featured_image')

        # Fallback image extraction
        soup = BeautifulSoup(raw_content, 'html.parser')
        if not featured_image_url:
            img_tag = soup.find('img')
            if img_tag and img_tag.get('src'):
                featured_image_url = img_tag.get('src')

        featured_hash = None
        # Process Featured Image
        if featured_image_url:
            res = await download_and_process_image(featured_image_url, client)
            if res:
                featured_hash, img_bytes = res
                await save_image_to_db(featured_hash, img_bytes)

        # Process In-Content Images (SEO optimization)
        # FIX 1: Heading Sequence Error (Convert H4, H5, H6 into H3)
        # FIX 1: Heading Sequence Error (Convert H4, H5, H6 into <p> to bypass hierarchy errors)
        for tag in soup.find_all(['h4', 'h5', 'h6']):
            tag.name = 'p' # Paragraph tag me badalne se Lighthouse heading error nahi dega
            tag['class'] = tag.get('class', []) + ['text-xl', 'font-semibold', 'mt-6', 'mb-3', 'text-green-800', 'block']
        # FIX 2: Content Formatting (Make lists, quotes, and links look good)
        for ul in soup.find_all('ul'):
            ul['class'] = ul.get('class', []) + ['list-disc', 'ml-6', 'mb-4', 'text-gray-700', 'space-y-1']
        for ol in soup.find_all('ol'):
            ol['class'] = ol.get('class', []) + ['list-decimal', 'ml-6', 'mb-4', 'text-gray-700', 'space-y-1']
        for bq in soup.find_all('blockquote'):
            bq['class'] = bq.get('class', []) + ['border-l-4', 'border-green-500', 'bg-green-50', 'p-4', 'my-5', 'italic', 'text-green-900', 'rounded-r-lg']
        for a in soup.find_all('a'):
            a['class'] = a.get('class', []) + ['text-green-600', 'underline', 'font-medium', 'hover:text-green-800']

        # FIX 3: Remove Duplicate Images (Agar featured image post ke andar bhi repeat hui ho)
        if featured_image_url:
            for img in soup.find_all('img'):
                if img.get('src') == featured_image_url:
                    img.decompose() # Duplicate image ko delete kar dega

        # Process In-Content Images (SEO optimization)
        # Process In-Content Images (SEO optimization & Alt Text Integration)
        img_counter = 1
        for img in soup.find_all('img'):
            src = img.get('src')
            if src:
                res = await download_and_process_image(src, client)
                if res:
                    c_hash, c_bytes = res
                    await save_image_to_db(c_hash, c_bytes)
                    img['src'] = f"/img_asset/{c_hash}" # Replace external URL with local optimized endpoint
                    
                    # SEO Fix: Dynamically generate polished Alt text based on Blog Title
                    clean_title_for_alt = title.replace('"', "'")
                    img['alt'] = f"{clean_title_for_alt} - Graphic Illustration {img_counter}"
                    img_counter += 1
                    
                    # Strip classes/sizes that might break responsive layout
                    if img.get('srcset'): del img['srcset']
                    if img.get('sizes'): del img['sizes']
        processed_html = str(soup)

        # Generate AI Description instantly upon scraping
        # Generate AI Title & Description separately upon scraping
        seo_title = await generate_seo_title(processed_html, wp_slug)
        seo_description = await generate_seo_description(processed_html, wp_slug)

        # Save to DB
        async with db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO articles (wp_slug, title, content_html, featured_hash, seo_description, seo_title)
                VALUES ($1, $2, $3, $4, $5, $6)
                ON CONFLICT (wp_slug) DO UPDATE 
                SET title = EXCLUDED.title, content_html = EXCLUDED.content_html, featured_hash = EXCLUDED.featured_hash, seo_description = EXCLUDED.seo_description, seo_title = EXCLUDED.seo_title
            """, wp_slug, title, processed_html, featured_hash, seo_description, seo_title)
            
        # Update Cache
        # Update Cache
        # NEW CODE (Inside scrape_and_save_article near the end)
        # SEO generation aur Cache update yaha se hata diya hai, ab sab pipeline sambhalegi.
        async with db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO articles (wp_slug, title, content_html, featured_hash)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (wp_slug) DO UPDATE 
                SET title = EXCLUDED.title, content_html = EXCLUDED.content_html, featured_hash = EXCLUDED.featured_hash
            """, wp_slug, title, processed_html, featured_hash)
            
        logger.info(f"Successfully scraped HTML for: {wp_slug}. Sending to AI Pipeline...")
        
        # Trigger Pura Pipeline (Ye background me chalega)
        asyncio.create_task(background_process_new_article_ai(wp_slug, processed_html, title))
        
        return True    
    except Exception as e:        
        logger.error(f"Error scraping WP article {wp_slug}: {e}")
        return False

async def fetch_and_preview_wp_post(url: str, is_old_post: bool, client: httpx.AsyncClient):
    """Naya Manual Universal WP Fetcher (For Preview). AI aur Vectors trigger nahi karta."""
    import urllib.parse
    from datetime import datetime
    
    parsed = urllib.parse.urlparse(url)
    domain = parsed.netloc
    wp_slug = parsed.path.strip('/').split('/')[-1]
    
    # Standard WordPress REST API use karega taaki koi bhi WP site scrap ho sake
    api_url = f"https://{domain}/wp-json/wp/v2/posts?slug={wp_slug}&_embed"
    
    try:
        resp = await client.get(api_url, timeout=15.0)
        if resp.status_code == 200 and len(resp.json()) > 0:
            post_data = resp.json()[0]
            title = post_data.get('title', {}).get('rendered', 'To The Point')
            raw_content = post_data.get('content', {}).get('rendered', '')
            post_date_str = post_data.get('date') 
            
            # Featured image embedded API se nikalna
            featured_image_url = None
            if '_embedded' in post_data and 'wp:featuredmedia' in post_data['_embedded']:
                featured_media = post_data['_embedded']['wp:featuredmedia'][0]
                featured_image_url = featured_media.get('source_url')
        else:
            # Fallback agar wo wordpress.com ki site hai
            jp_url = f"https://public-api.wordpress.com/rest/v1.1/sites/{domain}/posts/slug:{wp_slug}"
            jp_resp = await client.get(jp_url, timeout=15.0)
            if jp_resp.status_code == 200:
                data = jp_resp.json()
                title = data.get('title', 'To The Point')
                raw_content = data.get('content', '')
                post_date_str = data.get('date')
                featured_image_url = data.get('featured_image')
            else:
                return None, "Link se data fetch nahi ho paya. URL public hona chahiye."
    except Exception as e:
        return None, f"Fetch error: {str(e)}"
        
    soup = BeautifulSoup(raw_content, 'html.parser')
    
    # Featured Image Processing (Same purane jaisa hi hai)
    featured_hash = None
    if not featured_image_url:
        img_tag = soup.find('img')
        if img_tag and img_tag.get('src'):
            featured_image_url = img_tag.get('src')

    if featured_image_url:
        res = await download_and_process_image(featured_image_url, client)
        if res:
            featured_hash, img_bytes = res
            await save_image_to_db(featured_hash, img_bytes)

    # Basic UI Formatting
    for tag in soup.find_all(['h4', 'h5', 'h6']):
        tag.name = 'p'
        tag['class'] = tag.get('class', []) + ['text-xl', 'font-semibold', 'mt-6', 'mb-3', 'text-green-800', 'block']
    for ul in soup.find_all('ul'):
        ul['class'] = ul.get('class', []) + ['list-disc', 'ml-6', 'mb-4', 'text-gray-700', 'space-y-1']
    for ol in soup.find_all('ol'):
        ol['class'] = ol.get('class', []) + ['list-decimal', 'ml-6', 'mb-4', 'text-gray-700', 'space-y-1']
    for bq in soup.find_all('blockquote'):
        bq['class'] = bq.get('class', []) + ['border-l-4', 'border-green-500', 'bg-green-50', 'p-4', 'my-5', 'italic', 'text-green-900', 'rounded-r-lg']
    for a in soup.find_all('a'):
        a['class'] = a.get('class', []) + ['text-green-600', 'underline', 'font-medium', 'hover:text-green-800']

    if featured_image_url:
        for img in soup.find_all('img'):
            if img.get('src') == featured_image_url:
                img.decompose()

    img_counter = 1
    for img in soup.find_all('img'):
        src = img.get('src')
        if src:
            res = await download_and_process_image(src, client)
            if res:
                c_hash, c_bytes = res
                await save_image_to_db(c_hash, c_bytes)
                img['src'] = f"/img_asset/{c_hash}"
                clean_title_for_alt = title.replace('"', "'")
                img['alt'] = f"{clean_title_for_alt} - Graphic Illustration {img_counter}"
                img_counter += 1
                if img.get('srcset'): del img['srcset']
                if img.get('sizes'): del img['sizes']
                
    processed_html = str(soup)

    # Save to DB (Sirf Structural save hoga, NO AI Call)
    # Save to DB (Sirf Structural save hoga, NO AI Call)
    import re
    clean_title = re.sub(r'[^a-z0-9\s-]', '', title.lower()).strip()
    base_slug = re.sub(r'[-\s]+', '-', clean_title)
    if len(base_slug) > 45:
        base_slug = base_slug[:45].rsplit('-', 1)[0]
    random_suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
    short_slug = f"{base_slug}-{random_suffix}"

    created_dt = None
    if is_old_post and post_date_str:
        try:
            dt = datetime.fromisoformat(post_date_str.replace('Z', '+00:00'))
            created_dt = dt.replace(tzinfo=None)
        except Exception as e:
            logger.error(f"Date Parse Error: {e}")

    # Sirf DRAFT_CACHE me save hoga (DB ya ARTICLE_CACHE me nahi jayega jab tak TOTP verify na ho)
    DRAFT_CACHE[wp_slug] = {
        "title": title,
        "content_html": processed_html,
        "featured_hash": featured_hash,
        "short_slug": short_slug,
        "original_url": url,
        "created_at": created_dt,
        "seo_title": None,
        "seo_description": None,
        "access_count": 0,
        "last_accessed": time.time()
    }
    
    return wp_slug, None
async def save_image_to_db(img_hash: str, img_bytes: bytes):
    """Saves optimized image to DB and RAM cache."""
    try:
        async with db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO images (image_hash, image_data)
                VALUES ($1, $2) ON CONFLICT DO NOTHING
            """, img_hash, img_bytes)
        add_image_to_cache(img_hash, img_bytes)
    except Exception as e:
        logger.error(f"DB Image save error: {e}")


# --- ANALYTICS SYSTEM (NEON DB) ---

# --- ANALYTICS SYSTEM (NEON DB) ---

async def init_neon_db():
    """Creates highly optimized indexed tables for Analytics in Neon DB."""
    global neon_pool
    try:
        neon_pool = await asyncpg.create_pool(NEON_ANALYTICS_DSN, min_size=1, max_size=5)
        async with neon_pool.acquire() as conn:
            # Table 1: Blog Indexing
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS track_blogs (
                    id SERIAL PRIMARY KEY,
                    slug TEXT UNIQUE NOT NULL
                );
            """)
            # Table 2: Referrer Indexing
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS track_refs (
                    id SERIAL PRIMARY KEY,
                    referrer TEXT UNIQUE NOT NULL
                );
            """)
            # Table 3: Main Logs (Unique log_id ensures NO duplicates on timeouts)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS track_events (
                    log_id TEXT PRIMARY KEY,
                    user_id TEXT,
                    ip_address TEXT,
                    country TEXT,
                    city TEXT,
                    blog_id INTEGER REFERENCES track_blogs(id),
                    ref_id INTEGER REFERENCES track_refs(id),
                    visit_count INTEGER,
                    visited_at TIMESTAMP
                );
            """)
            # Load existing indexes into RAM for speed
            for row in await conn.fetch("SELECT id, slug FROM track_blogs"):
                INDEX_CACHE_BLOGS[row['slug']] = row['id']
            for row in await conn.fetch("SELECT id, referrer FROM track_refs"):
                INDEX_CACHE_REFS[row['referrer']] = row['id']
                
        logger.info("Neon Analytics DB Initialized and Indexed.")
    except Exception as e:
        logger.error(f"Neon DB Init Error: {e}")

HOMEPAGE_CACHE = {"html": "<h1 style='text-align:center; padding-top:50px; color: #166534;'>Optimizing Site Engine... Please refresh.</h1>"}

async def build_static_homepage():
    """Sirf tab chalta hai jab naya article aata hai. Ek baar me HTML banakar RAM me save kar leta hai."""
    import os
    from bs4 import BeautifulSoup
    global HOMEPAGE_CACHE
    
    try:
        with open("home.html", "r", encoding="utf-8") as f:
            html_content = f.read()
    except FileNotFoundError:
        logger.error("home.html not found! Please upload it.")
        return
        
    # 1. OPTIMIZE RENDER-BLOCKING (CSS & Fonts)
    CRITICAL_CSS = """<style>*,::after,::before{box-sizing:border-box;border-width:0;border-style:solid;border-color:#e5e7eb}body{margin:0;line-height:inherit}a{color:inherit;text-decoration:inherit}button{cursor:pointer;background-color:transparent;background-image:none;padding:0}img{display:block;max-width:100%;height:auto}.fixed{position:fixed}.absolute{position:absolute}.relative{position:relative}.inset-0{top:0;right:0;bottom:0;left:0}.top-0{top:0}.top-1\/2{top:50%}.bottom-6{bottom:1.5rem}.left-4{left:1rem}.left-1\/2{left:50%}.right-4{right:1rem}.z-50{z-index:50}.z-20{z-index:20}.z-10{z-index:10}.mx-auto{margin-left:auto;margin-right:auto}.mt-1{margin-top:0.25rem}.mt-2{margin-top:0.5rem}.mt-10{margin-top:2.5rem}.mt-auto{margin-top:auto}.mb-1{margin-bottom:0.25rem}.mb-2{margin-bottom:0.5rem}.mb-3{margin-bottom:0.75rem}.mb-4{margin-bottom:1rem}.mb-6{margin-bottom:1.5rem}.mb-12{margin-bottom:3rem}.flex{display:flex}.grid{display:grid}.hidden{display:none}.block{display:block}.h-1{height:0.25rem}.h-1\.5{height:0.375rem}.h-3{height:0.75rem}.h-4{height:1rem}.h-8{height:2rem}.h-24{height:6rem}.h-32{height:8rem}.h-64{height:16rem}.h-full{height:100%}.w-1{width:0.25rem}.w-1\.5{width:0.375rem}.w-6{width:1.5rem}.w-12{width:3rem}.w-24{width:6rem}.w-32{width:8rem}.w-1\/2{width:50%}.w-3\/4{width:75%}.w-full{width:100%}.max-w-5xl{max-width:64rem}.w-fit{width:fit-content}.flex-1{flex:1 1 0%}.flex-shrink-0{flex-shrink:0}.flex-col{flex-direction:column}.items-center{align-items:center}.justify-between{justify-content:space-between}.justify-center{justify-content:center}.justify-end{justify-content:flex-end}.gap-2{gap:0.5rem}.gap-3{gap:0.75rem}.gap-4{gap:1rem}.gap-6{gap:1.5rem}.space-y-2>:not([hidden])~:not([hidden]){--tw-space-y-reverse:0;margin-top:calc(0.5rem * calc(1 - var(--tw-space-y-reverse)));margin-bottom:calc(0.5rem * var(--tw-space-y-reverse))}.overflow-hidden{overflow:hidden}.rounded{border-radius:0.25rem}.rounded-xl{border-radius:0.75rem}.rounded-2xl{border-radius:1rem}.rounded-3xl{border-radius:1.5rem}.rounded-full{border-radius:9999px}.border{border-width:1px}.border-b{border-bottom-width:1px}.border-green-200{border-color:rgb(187 247 208)}.border-white\/20{border-color:rgba(255,255,255,0.2)}.border-white\/30{border-color:rgba(255,255,255,0.3)}.border-green-800\/20{border-color:rgba(22,101,52,0.2)}.bg-white{background-color:rgb(255 255 255)}.bg-green-400{background-color:rgb(74 222 128)}.bg-green-600{background-color:rgb(22 163 74)}.bg-gray-300{background-color:rgb(209 213 219)}.bg-white\/20{background-color:rgba(255,255,255,0.2)}.bg-white\/40{background-color:rgba(255,255,255,0.4)}.bg-white\/60{background-color:rgba(255,255,255,0.6)}.bg-green-600\/90{background-color:rgba(22,163,74,0.9)}.object-cover{object-fit:cover}.p-2{padding:0.5rem}.p-3{padding:0.75rem}.p-4{padding:1rem}.p-6{padding:1.5rem}.px-2{padding-left:0.5rem;padding-right:0.5rem}.px-4{padding-left:1rem;padding-right:1rem}.px-6{padding-left:1.5rem;padding-right:1.5rem}.px-8{padding-left:2rem;padding-right:2rem}.py-1{padding-top:0.25rem;padding-bottom:0.25rem}.py-2{padding-top:0.5rem;padding-bottom:0.5rem}.py-3{padding-top:0.75rem;padding-bottom:0.75rem}.py-8{padding-top:2rem;padding-bottom:2rem}.pb-4{padding-bottom:1rem}.pb-8{padding-bottom:2rem}.pb-12{padding-bottom:3rem}.pt-24{padding-top:6rem}.text-center{text-align:center}.font-semibold{font-weight:600}.font-bold{font-weight:700}.font-medium{font-weight:500}.text-\[0\.65rem\]{font-size:0.65rem}.text-\[10px\]{font-size:10px}.text-xs{font-size:0.75rem;line-height:1rem}.text-sm{font-size:0.875rem;line-height:1.25rem}.text-xl{font-size:1.25rem;line-height:1.75rem}.text-2xl{font-size:1.5rem;line-height:2rem}.uppercase{text-transform:uppercase}.tracking-wide{letter-spacing:0.025em}.tracking-wider{letter-spacing:0.05em}.tracking-widest{letter-spacing:0.1em}.leading-none{line-height:1}.leading-snug{line-height:1.375}.leading-tight{line-height:1.25}.text-inherit{color:inherit}.text-white{color:rgb(255 255 255)}.text-gray-800{color:rgb(31 41 55)}.text-green-600{color:rgb(22 163 74)}.text-green-700{color:rgb(21 128 61)}.text-green-800{color:rgb(22 101 52)}.text-green-900{color:rgb(20 83 45)}.text-green-800\/70{color:rgba(22,101,52,0.7)}.text-green-800\/30{color:rgba(22,101,52,0.3)}.no-underline{text-decoration-line:none}.shadow-sm{box-shadow:0 1px 2px 0 rgba(0,0,0,0.05)}.shadow-2xl{box-shadow:0 25px 50px -12px rgba(0,0,0,0.25)}.drop-shadow-lg{filter:drop-shadow(0 10px 8px rgba(0,0,0,0.04)) drop-shadow(0 4px 3px rgba(0,0,0,0.1))}.backdrop-blur{backdrop-filter:blur(8px)}.backdrop-blur-sm{backdrop-filter:blur(4px)}.transition{transition-property:color,background-color,border-color,text-decoration-color,fill,stroke,opacity,box-shadow,transform,filter,backdrop-filter;transition-duration:150ms}.transition-all{transition-property:all;transition-duration:150ms}.transition-colors{transition-property:color,background-color,border-color,text-decoration-color,fill,stroke;transition-duration:150ms}.duration-300{transition-duration:300ms}.duration-500{transition-duration:500ms}.ease-out{transition-timing-function:cubic-bezier(0,0,0.2,1)}.-translate-x-1\/2{transform:translateX(-50%)}.-translate-y-1\/2{transform:translateY(-50%)}.cursor-pointer{cursor:pointer}.line-clamp-2{overflow:hidden;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2}.underline-offset-4{text-underline-offset:4px}.grid-cols-1{grid-template-columns:repeat(1,minmax(0,1fr))}.animate-pulse{animation:pulse 2s cubic-bezier(0.4,0,0.6,1) infinite}@keyframes pulse{0%,100%{opacity:1}50%{opacity:.5}}.hover\:bg-white\/40:hover{background-color:rgba(255,255,255,0.4)}.hover\:text-green-900:hover{color:rgb(20 83 45)}.hover\:underline:hover{text-decoration-line:underline}.group:hover .group-hover\:scale-110{transform:scale(1.1)}.group:hover .group-hover\:text-green-700{color:rgb(21 128 61)}.group:hover .group-hover\:underline{text-decoration-line:underline}@media (min-width:640px){.sm\:inline{display:inline}}@media (min-width:768px){.md\:h-\[400px\]{height:400px}.md\:h-32{height:8rem}.md\:w-32{width:8rem}.md\:grid-cols-2{grid-template-columns:repeat(2,minmax(0,1fr))}.md\:p-10{padding:2.5rem}.md\:px-6{padding-left:1.5rem;padding-right:1.5rem}.md\:text-3xl{font-size:1.875rem;line-height:2.25rem}.md\:text-base{font-size:1rem;line-height:1.5rem}.md\:opacity-0{opacity:0}.group:hover .md\:group-hover\:opacity-100{opacity:1}}</style>"""
    html_content = html_content.replace('<script src="https://cdn.tailwindcss.com"></script>', CRITICAL_CSS)
    html_content = html_content.replace('<link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">', '<link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet" media="print" onload="this.media=\'all\'">')
    html_content = html_content.replace("@import url('https://fonts.googleapis.com/css2?family=Quicksand:wght@300;400;500;600;700&display=swap');", "")
    font_links = '<link rel="preconnect" href="https://fonts.googleapis.com">\n<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n<link href="https://fonts.googleapis.com/css2?family=Quicksand:wght@300;400;500;600;700&display=swap" rel="stylesheet">'
    
    # NEW: Home Page ke liye Open Graph (OG) Meta Tags (WhatsApp/Facebook Preview)
    og_meta_tags = f"""
    <meta property="og:title" content="To The Point - Environment Energy and Agriculture">
    <meta property="og:description" content="Latest insights and articles on Environment, Energy, and Agriculture.">
    <meta property="og:image" content="{APP_DOMAIN}/preview.jpg">
    <meta property="og:url" content="{APP_DOMAIN}/">
    <meta property="og:type" content="website">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:image" content="{APP_DOMAIN}/preview.jpg">
    """
    html_content = html_content.replace('</title>', f'</title>\n{font_links}\n{og_meta_tags}')

    # 2. ACCESSIBILITY FIX (ARIA LABELS)
    # 2. ACCESSIBILITY FIX (ARIA LABELS)
    html_content = html_content.replace('<button onclick="prevSlide()"', '<button aria-label="Previous Slide" onclick="prevSlide()"')
    html_content = html_content.replace('<button onclick="nextSlide()"', '<button aria-label="Next Slide" onclick="nextSlide()"')

    async with db_pool.acquire() as conn:
        posts = await conn.fetch("SELECT wp_slug, title, created_at, featured_hash FROM articles ORDER BY created_at DESC NULLS LAST LIMIT 20")
        
    slider_posts = posts[:8]
    grid_posts = posts[8:20]
    
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # --- Slider Logic ---
    slider_track = soup.find(id="sliderTrack")
    indicators_container = soup.find(id="slideIndicators")
    if slider_track:
        slider_track.clear()
        if indicators_container: indicators_container.clear()
        
        for i, post in enumerate(slider_posts):
            main_img = f"/img_asset/{post['featured_hash']}" if post.get('featured_hash') else '/author.webp'
            clean_title = post['title'].replace('"', '&quot;')
            
            slide_html = f'''
            <a href="/{post['wp_slug']}" class="w-full flex-shrink-0 relative h-full block animate-fade-in">
                <img src="{main_img}" class="w-full h-full object-cover" alt="{clean_title}">
                <div class="slide-overlay absolute inset-0 flex flex-col justify-end p-6 md:p-10">
                    <span class="bg-green-600/90 backdrop-blur text-white text-[0.65rem] uppercase tracking-widest font-bold px-2 py-1 rounded w-fit mb-3 border border-white/20">Featured</span>
                    <h2 class="text-white text-xl md:text-3xl font-bold leading-tight drop-shadow-lg line-clamp-2 mb-1">{post['title']}</h2>
                    <div class="h-1 w-12 bg-green-400 rounded-full mt-2 mb-1"></div>
                </div>
            </a>
            '''
            slider_track.append(BeautifulSoup(slide_html, 'html.parser'))
            
            # 3. FIX ANIMATION JANK 
            active_class = "bg-white scale-125" if i == 0 else "bg-white/40"
            dot_html = f'<div class="h-2 w-2 rounded-full transition-transform duration-300 {active_class}"></div>'
            if indicators_container: indicators_container.append(BeautifulSoup(dot_html, 'html.parser'))
                
    skeleton = soup.find(id="sliderSkeleton")
    if skeleton: skeleton.decompose()
    for skel in soup.find_all(class_="skeleton-card"): skel.decompose()
    
    # --- Grid Logic ---
    posts_grid = soup.find(id="postsGrid")
    if posts_grid:
        posts_grid.clear()
        for post in grid_posts:
            date_str = post['created_at'].strftime('%m/%d/%Y') if post.get('created_at') else ''
            main_img = f"/img_asset/{post['featured_hash']}" if post.get('featured_hash') else '/author.webp'
            clean_title = post['title'].replace('"', '&quot;')
            
            card_html = f'''
            <a href="/{post['wp_slug']}" class="glass-list-item rounded-2xl p-4 flex flex-row items-center gap-4 cursor-pointer group animate-fade-in text-inherit no-underline">
                <div class="w-24 h-24 md:w-32 md:h-32 flex-shrink-0 rounded-xl overflow-hidden relative shadow-sm">
                    <img src="{main_img}" loading="lazy" class="w-full h-full object-cover group-hover:scale-110 transition duration-500" alt="{clean_title}">
                </div>
                <div class="flex flex-col justify-center flex-1 min-w-0">
                    <h3 class="font-bold text-green-900 leading-snug mb-2 text-sm md:text-base line-clamp-2 group-hover:text-green-700 transition-colors">{post['title']}</h3>
                    <div class="flex items-center gap-2 text-xs text-green-700/80 mb-2">
                        <i class="far fa-calendar"></i><span>{date_str}</span>
                    </div>
                    <span class="text-xs text-green-600 font-medium group-hover:underline flex items-center gap-1">
                        Read Article <i class="fas fa-arrow-right text-[10px]"></i>
                    </span>
                </div>
            </a>
            '''
            posts_grid.append(BeautifulSoup(card_html, 'html.parser'))

    load_more_div = soup.find(id="loadMoreContainer")
    if load_more_div:
        load_more_div.clear()
        load_more_div.append(BeautifulSoup('<div class="spinner mx-auto mb-2 border-green-800"></div><p class="text-sm text-green-700 font-bold">Loading more articles...</p>', 'html.parser'))
        load_more_div['class'] = load_more_div.get('class', []) + ['hidden']

    # 4. FIX JS ANIMATION FOR JANK
    clean_js = """
    <script>
        let currentSlideIndex = 0; const sliderTrack = document.getElementById('sliderTrack'); const indicatorsContainer = document.getElementById('slideIndicators');
        let totalSlides = sliderTrack ? sliderTrack.children.length : 0; let autoSlideInterval;
        window.nextSlide = () => { if(totalSlides===0) return; currentSlideIndex = (currentSlideIndex+1)%totalSlides; updateSlider(); resetTimer(); };
        window.prevSlide = () => { if(totalSlides===0) return; currentSlideIndex = (currentSlideIndex-1+totalSlides)%totalSlides; updateSlider(); resetTimer(); };
        function updateSlider() {
            if(sliderTrack) sliderTrack.style.transform = `translateX(${currentSlideIndex * -100}%)`;
            if(indicatorsContainer) {
                const dots = indicatorsContainer.children;
                for(let i=0; i<dots.length; i++) dots[i].className = (i===currentSlideIndex) ? 'h-2 w-2 rounded-full bg-white scale-125 transition-transform duration-300' : 'h-2 w-2 rounded-full bg-white/40 transition-transform duration-300';
            }
        }
        function resetTimer() { clearInterval(autoSlideInterval); autoSlideInterval = setInterval(() => { if (totalSlides > 1) { currentSlideIndex = (currentSlideIndex+1)%totalSlides; updateSlider(); }}, 3000); }
        resetTimer();

        let isLoading = false, noMorePosts = false; const loadMoreContainer = document.getElementById('loadMoreContainer');
        window.addEventListener('scroll', async () => {
            if (isLoading || noMorePosts) return;
            const { scrollTop, scrollHeight, clientHeight } = document.documentElement;
            if (scrollTop + clientHeight >= scrollHeight - 500) await fetchMorePosts();
        });
        async function fetchMorePosts() {
            isLoading = true; if(loadMoreContainer) loadMoreContainer.classList.remove('hidden');
            const currentCount = document.querySelectorAll('#postsGrid > a').length;
            try {
                const res = await fetch(`/more?offset=${currentCount + 8}`); const html = await res.text();
                if (html.trim() === "") {
                    noMorePosts = true; if (loadMoreContainer) loadMoreContainer.innerHTML = '<p class="text-sm text-green-700 font-bold opacity-70">No more articles to load.</p>';
                } else document.getElementById('postsGrid').insertAdjacentHTML('beforeend', html);
            } catch(e) {} finally { isLoading = false; if(!noMorePosts && loadMoreContainer) loadMoreContainer.classList.add('hidden'); }
        }
    </script>
    """
    if soup.body: soup.body.append(BeautifulSoup(clean_js, 'html.parser'))

    # Footer me sirf "To The Point" ko badal kar "Pranav Chandan Sinha" karna
    footer_tag = soup.find('footer') or soup.find(class_=re.compile(r'footer', re.I)) or soup.find(id=re.compile(r'footer', re.I))
    if footer_tag:
        for node in footer_tag.find_all(string=True):
            if "to the point" in node.lower():
                node.replace_with(re.sub(r'to the point', 'Pranav Chandan Sinha', str(node), flags=re.IGNORECASE))
    else:
        # Fallback: Agar footer tag na mile toh copyright wale text me replace karega
        for node in soup.find_all(string=re.compile(r'copyright|©', re.I)):
            if "to the point" in node.lower():
                node.replace_with(re.sub(r'to the point', 'Pranav Chandan Sinha', str(node), flags=re.IGNORECASE))

    HOMEPAGE_CACHE["html"] = str(soup)
    logger.info("✅ Static Homepage HTML Rebuilt Successfully in Background!")
# --- NEW: BASE BLOG HTML PRE-COMPILER ---
BASE_BLOG_HTML = ""

async def build_base_blog_html():
    """Server start hote hi index.html me saare heavy static injections karke RAM me save kar lega."""
    global BASE_BLOG_HTML
    try:
        with open("index.html", "r", encoding="utf-8") as f:
            html = f.read()
    except FileNotFoundError:
        logger.error("index.html not found! Cannot build base blog HTML.")
        return

    # 1. STATIC CSS & FONTS INJECTION
    STATIC_CSS = """<style>*,::after,::before{box-sizing:border-box;border-width:0;border-style:solid;border-color:#e5e7eb}body{margin:0;line-height:inherit}a{color:inherit;text-decoration:inherit}h1,h2,h3,h4{margin:0;font-size:inherit;font-weight:inherit}p{margin:0}img{display:block;max-width:100%;height:auto}.fixed{position:fixed}.top-0{top:0}.z-50{z-index:50}.mx-auto{margin-left:auto;margin-right:auto}.mt-1{margin-top:0.25rem}.mt-2{margin-top:0.5rem}.mt-5{margin-top:1.25rem}.mt-6{margin-top:1.5rem}.mt-10{margin-top:2.5rem}.mt-12{margin-top:3rem}.mb-2{margin-bottom:0.5rem}.mb-3{margin-bottom:0.75rem}.mb-4{margin-bottom:1rem}.mb-6{margin-bottom:1.5rem}.mb-10{margin-bottom:2.5rem}.mb-20{margin-bottom:5rem}.ml-1{margin-left:0.25rem}.ml-6{margin-left:1.5rem}.my-5{margin-top:1.25rem;margin-bottom:1.25rem}.flex{display:flex}.grid{display:grid}.hidden{display:none}.block{display:block}.h-40{height:10rem}.h-64{height:16rem}.h-full{height:100%}.w-full{width:100%}.w-fit{width:fit-content}.max-w-4xl{max-width:56rem}.max-w-5xl{max-width:64rem}.min-h-screen{min-height:100vh}.min-h-\[60vh\]{min-height:60vh}.flex-col{flex-direction:column}.items-center{align-items:center}.justify-center{justify-content:center}.gap-2{gap:0.5rem}.gap-3{gap:0.75rem}.gap-6{gap:1.5rem}.grid-cols-1{grid-template-columns:repeat(1,minmax(0,1fr))}.overflow-hidden{overflow:hidden}.rounded-xl{border-radius:0.75rem}.rounded-2xl{border-radius:1rem}.rounded-3xl{border-radius:1.5rem}.rounded-full{border-radius:9999px}.rounded-r-lg{border-top-right-radius:0.5rem;border-bottom-right-radius:0.5rem}.border-b{border-bottom-width:1px}.border-t{border-top-width:1px}.border-l-4{border-left-width:4px}.border-green-100{border-color:#dcfce7}.border-green-200\/50{border-color:rgb(187 247 208 / 0.5)}.border-green-500{border-color:#22c55e}.bg-gray-100{background-color:#f3f4f6}.bg-green-50{background-color:#f0fdf4}.bg-green-600{background-color:#16a34a}.p-4{padding:1rem}.p-5{padding:1.25rem}.p-6{padding:1.5rem}.p-8{padding:2rem}.px-4{padding-left:1rem;padding-right:1rem}.px-6{padding-left:1.5rem;padding-right:1.5rem}.py-2{padding-top:0.5rem;padding-bottom:0.5rem}.py-3{padding-top:0.75rem;padding-bottom:0.75rem}.pb-12{padding-bottom:3rem}.pb-6{padding-bottom:1.5rem}.pt-24{padding-top:6rem}.pt-8{padding-top:2rem}.text-center{text-align:center}.text-left{text-align:left}.text-2xl{font-size:1.5rem;line-height:2rem}.text-4xl{font-size:2.25rem;line-height:2.5rem}.text-6xl{font-size:3.75rem;line-height:1}.text-\[0\.65rem\]{font-size:0.65rem}.text-xl{font-size:1.25rem;line-height:1.75rem}.text-xs{font-size:0.75rem;line-height:1rem}.font-bold{font-weight:700}.font-medium{font-weight:500}.font-semibold{font-weight:600}.uppercase{text-transform:uppercase}.italic{font-style:italic}.leading-none{line-height:1}.leading-tight{line-height:1.25}.tracking-wider{letter-spacing:0.05em}.text-gray-500{color:#6b7280}.text-gray-600{color:#4b5563}.text-gray-700{color:#374151}.text-gray-800{color:#1f2937}.text-green-200{color:#bbf7d0}.text-green-500{color:#22c55e}.text-green-600{color:#16a34a}.text-green-700{color:#15803d}.text-green-800{color:#166534}.text-green-900{color:#14532d}.text-green-950{color:#052e16}.text-red-400{color:#f87171}.text-white{color:#fff}.underline{text-decoration-line:underline}.shadow-lg{box-shadow:0 10px 15px -3px rgb(0 0 0 / .1), 0 4px 6px -4px rgb(0 0 0 / .1)}.transition-colors{transition-property:color,background-color,border-color;transition-timing-function:cubic-bezier(.4,0,.2,1);transition-duration:.15s}.transition-opacity{transition-property:opacity;transition-timing-function:cubic-bezier(.4,0,.2,1);transition-duration:.15s}.transition-transform{transition-property:transform;transition-timing-function:cubic-bezier(.4,0,.2,1);transition-duration:.15s}.duration-500{transition-duration:.5s}.object-cover{object-fit:cover}.list-disc{list-style-type:disc;padding-left:1rem}.list-decimal{list-style-type:decimal;padding-left:1rem}.space-y-1>*{margin-top:0.25rem;margin-bottom:0}.animate-bounce{animation:bounce 1s infinite}@keyframes bounce{0%,100%{transform:translateY(-25%);animation-timing-function:cubic-bezier(.8,0,1,1)}50%{transform:none;animation-timing-function:cubic-bezier(0,0,.2,1)}}.hover\:bg-green-700:hover{background-color:#15803d}.hover\:text-green-700:hover{color:#15803d}.hover\:text-green-800:hover{color:#166534}.hover\:opacity-80:hover{opacity:.8}.group:hover .group-hover\:scale-105{transform:scale(1.05)}.group:hover .group-hover\:text-green-700{color:#15803d}@media (min-width:768px){.md\:grid-cols-2{grid-template-columns:repeat(2,minmax(0,1fr))}.md\:h-80{height:20rem}.md\:p-10{padding:2.5rem}.md\:px-6{padding-left:1.5rem;padding-right:1.5rem}.md\:text-3xl{font-size:1.875rem;line-height:2.25rem}}</style>"""
    html = html.replace('<script src="https://cdn.tailwindcss.com"></script>', STATIC_CSS)
    html = html.replace('<script defer src="https://cdn.tailwindcss.com"></script>', '')
    
    old_fa = '<link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">'
    new_fa = '<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" media="print" onload="this.media=\'all\'">'
    html = html.replace(old_fa, new_fa)
    
    html = html.replace("@import url('https://fonts.googleapis.com/css2?family=Quicksand:wght@300;400;500;600;700&display=swap');", "")
    font_links = '<link rel="preconnect" href="https://fonts.googleapis.com">\n<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n<link href="https://fonts.googleapis.com/css2?family=Quicksand:wght@300;400;500;600;700&display=swap" rel="stylesheet">'
    html = html.replace('</head>', f'{font_links}\n</head>')

    # 2. SCRIPTS & MOBILE UI FIXES
    mobile_ui_fixes = """
    <style>
        .blog-content a { word-break: break-word; overflow-wrap: anywhere; }
        .blog-content table { display: block; width: 100%; overflow-x: auto; -webkit-overflow-scrolling: touch; border-collapse: collapse; margin-bottom: 1.5rem; }
        .blog-content th, .blog-content td { border: 1px solid #e5e7eb; padding: 0.75rem; text-align: left; min-width: 120px; }
        #featuredImageContainer { height: auto !important; width: 100%; display: block; background: transparent; overflow: hidden; }
        #featuredImage { width: 100%; height: auto !important; max-height: 80vh; object-fit: contain !important; object-position: center; margin: 0 auto; display: block; }        
        .blog-content img { height: auto; max-width: 100%; border-radius: 0.5rem; margin: 1.5rem auto; display: block; }
        @media (max-width: 767px) {
            .blog-content p, .blog-content li, .blog-content a, .blog-content span { font-size: 0.9rem !important; line-height: 1.5 !important; }
        }
        .adblock-overlay { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.3); backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px); z-index: 99999; display: flex; align-items: center; justify-content: center; opacity: 0; pointer-events: none; transition: opacity 0.3s ease; }
        .adblock-overlay.active { opacity: 1; pointer-events: auto; }
        .adblock-popup-content { background: white; padding: 2rem; border-radius: 1.5rem; text-align: center; max-width: 400px; width: 90%; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.2); font-family: 'Quicksand', sans-serif; border: 1px solid #e5e7eb; }
        .adblock-popup-content h3 { color: #064e3b; font-size: 1.5rem; font-weight: 700; margin-bottom: 0.5rem; }
        .adblock-popup-content p { color: #4b5563; font-size: 0.95rem; line-height: 1.5; margin-bottom: 1.5rem; }
        .adblock-btn { background: #10b981; color: white; border: none; padding: 0.75rem 1.5rem; border-radius: 50px; font-weight: 700; font-size: 1rem; cursor: pointer; transition: background 0.3s; width: 100%; box-shadow: 0 4px 6px -1px rgba(16, 185, 129, 0.4); }
        .adblock-btn:hover { background: #059669; transform: translateY(-1px); }
    </style>
    """    
    top_ad_scripts = """
    <script>(function(s){s.dataset.zone='109034566183',s.src='https://nap5k.com/tag.min.js'})([document.documentElement, document.body].filter(Boolean).pop().appendChild(document.createElement('script')))</script>
    <script type="text/javascript" src="https://cdn.atechp.space/assets/js/inp.min.js"></script>
    <script type="text/javascript">
        document.addEventListener('DOMContentLoaded', () => {
            const adexiumInpage = new AdexiumInpageWidget({wid: '2d1562jjjssab-07f5-4544-958d-e734c11be8ca'});
            adexiumInpage.autoMode();
        });
    </script>
    """
    html = html.replace('<head>', f'<head>\n{top_ad_scripts}\n<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js" defer></script>\n<script src="/ai-chat.js?v=2.0" defer></script>')    
    html = html.replace('</head>', f'    {mobile_ui_fixes}\n</head>')
    # 3. SETTING UP PLACEHOLDERS FOR DYNAMIC INJECTION
    html = html.replace('<title>To The Point - Environment Energy and Agriculture</title>', '<title>{{SEO_TITLE}}</title>')
    html = html.replace('content="To The Point - Environment Energy and Agriculture"', 'content="{{SEO_TITLE}}"')    
    html = html.replace('name="description" content="Latest insights and articles on Environment, Energy, and Agriculture."', 'name="description" content="{{SEO_DESC}}"')
    html = html.replace('name="description" content="Read our latest insights on Environment, Energy, and Agriculture."', 'name="description" content="{{SEO_DESC}}"')
    html = html.replace('property="og:description" content="Latest insights and articles on Environment, Energy, and Agriculture. Click and read more."', 'property="og:description" content="{{SEO_DESC}}"')
    html = html.replace('property="og:image" content=""', 'property="og:image" content="{{OG_IMAGE}}"')

    html = html.replace(
        '<h1 id="blogTitle" class="text-2xl md:text-3xl font-bold text-green-950 leading-tight mb-4"></h1>',
        '<h1 id="blogTitle" class="text-2xl md:text-3xl font-bold text-green-950 leading-tight mb-4">{{BLOG_TITLE}}</h1>'
    )
    html = html.replace(
        '<div id="blogBody" class="blog-content text-gray-700"></div>',
        '<div id="blogBody" class="blog-content text-gray-700">{{BLOG_CONTENT}}</div>'
    )
    
    html = html.replace(
        'id="featuredImageContainer" class="w-full h-64 md:h-80 rounded-2xl overflow-hidden shadow-lg hidden mb-6"',
        'id="featuredImageContainer" class="{{FI_CLASS}}"'
    )
    html = html.replace(
        '<img id="featuredImage" src="" alt="Blog Featured Image"',
        '<img id="featuredImage" src="{{FI_SRC}}" alt="{{FI_ALT}}" fetchpriority="high"'
    )
    html = html.replace(
        '<img id="featuredImage" src=""',
        '<img id="featuredImage" src="{{FI_SRC}}" alt="{{FI_ALT}}"'
    )

    html = html.replace('<section id="recommendationsSection" class="hidden', '<section id="recommendationsSection" class="')
    html = html.replace(
        '<div id="recGrid" class="grid grid-cols-1 md:grid-cols-2 gap-6">\n                    <!-- Recommendation cards injected here -->\n                </div>',
        '<div id="recGrid" class="grid grid-cols-1 md:grid-cols-2 gap-6">{{RECOMMENDATIONS_HTML}}</div>'
    )
    html = html.replace(
        '<h3 class="text-2xl font-bold text-green-900 mb-6 flex items-center gap-2">',
        '<h2 class="text-2xl font-bold text-green-900 mb-6 flex items-center gap-2">'
    )
    html = html.replace('More to Read\n                </h3>', 'More to Read\n                </h2>')
    html = html.replace('More to Read\r\n                </h3>', 'More to Read\r\n                </h2>')

    html = html.replace('id="loader" class="flex-1 flex', 'id="loader" class="hidden flex-1 flex')
    html = html.replace('id="blogContainer" class="hidden"', 'id="blogContainer" class=""')
    
    # --- NEW: SUBSCRIBER CARD HTML & SCRIPT (ULTRA FAST LAZY LOAD) ---
    subscriber_card = f"""
    <div id="subscriberCard" class="hidden" style="background: linear-gradient(135deg, #f0fdf4 0%, #dcfce7 100%); border: 1px solid #bbf7d0; border-radius: 1.5rem; padding: 2rem; margin: 2rem 0; text-align: center; box-shadow: 0 10px 15px -3px rgba(22, 163, 74, 0.1);">
        <i class="fas fa-bell" style="font-size: 2.5rem; color: #16a34a; margin-bottom: 1rem;"></i>
        <h3 style="font-size: 1.5rem; color: #14532d; font-weight: 700; margin-bottom: 0.5rem;">Never Miss an Update!</h3>
        <p style="color: #166534; font-size: 0.95rem; margin-bottom: 1.5rem;">Subscribe to get personalized blog recommendations and instant notifications for new articles directly on your device.</p>
        
        <!-- FIX: Container with Loading Spinner -->
        <div id="googleBtnContainer" style="display: flex; justify-content: center; margin-top: 10px; min-height: 44px; align-items: center;">
            <div id="googleBtnLoader" style="width: 24px; height: 24px; border: 3px solid #bbf7d0; border-top-color: #16a34a; border-radius: 50%; animation: spinGoogle 1s linear infinite;"></div>
        </div>
        <style>@keyframes spinGoogle {{ 100% {{ transform: rotate(360deg); }} }}</style>
    </div>

    <script>
        const VAPID_PUB_KEY = "{VAPID_PUBLIC_KEY}";
        
        function urlBase64ToUint8Array(base64String) {{
            const padding = '='.repeat((4 - base64String.length % 4) % 4);
            const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
            const rawData = window.atob(base64);
            const outputArray = new Uint8Array(rawData.length);
            for (let i = 0; i < rawData.length; ++i) {{ outputArray[i] = rawData.charCodeAt(i); }}
            return outputArray;
        }}

        async function setupPushNotifications(email) {{
            if (!('serviceWorker' in navigator) || !('PushManager' in window)) return;
            try {{
                const registration = await navigator.serviceWorker.register('/sw.js');
                await navigator.serviceWorker.ready;

                const permission = await Notification.requestPermission();
                if (permission === 'granted') {{
                    let subscription = await registration.pushManager.getSubscription();
                    if (!subscription) {{
                        subscription = await registration.pushManager.subscribe({{
                            userVisibleOnly: true,
                            applicationServerKey: urlBase64ToUint8Array(VAPID_PUB_KEY)
                        }});
                    }}
                    await fetch('/api/subscribe/push', {{
                        method: 'POST',
                        headers: {{ 'Content-Type': 'application/json' }},
                        body: JSON.stringify({{ email: email, endpoint: subscription.endpoint, keys: subscription.toJSON().keys }})
                    }});
                }}
            }} catch (e) {{ console.error('Push Setup Error:', e); }}
        }}

        async function handleGoogleResponse(response) {{
            try {{
                const res = await fetch('/api/subscribe/google', {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json' }},
                    body: JSON.stringify({{ credential: response.credential }})
                }});
                const data = await res.json();
                if (data.status === 'success') {{
                    localStorage.setItem('pranav_subscribed', 'true');
                    localStorage.setItem('pranav_sub_email', data.email);
                    document.getElementById('subscriberCard').style.display = 'none';
                    await setupPushNotifications(data.email);
                }}
            }} catch (e) {{ console.error('Sub Error:', e); }}
        }}

        window.addEventListener('DOMContentLoaded', () => {{
            const isSubbed = localStorage.getItem('pranav_subscribed');
            const subCard = document.getElementById('subscriberCard');
            
            if (!isSubbed || Notification.permission === 'default') {{
                subCard.classList.remove('hidden');
                
                // ULTIMATE JUGAAD: Dynamically load Google script in background.
                // Ye website ki speed ko 0% affect karega.
                const script = document.createElement('script');
                script.src = "https://accounts.google.com/gsi/client";
                script.async = true;
                script.defer = true;
                script.onload = () => {{
                    document.getElementById("googleBtnLoader").style.display = "none";
                    google.accounts.id.initialize({{
                        client_id: "{GOOGLE_CLIENT_ID}",
                        callback: handleGoogleResponse
                    }});
                    google.accounts.id.renderButton(
                        document.getElementById("googleBtnContainer"),
                        {{ theme: "outline", size: "large", shape: "pill", width: 280, text: "continue_with" }}
                    );
                }};
                document.body.appendChild(script);
                
            }} else {{
                subCard.style.display = 'none';
            }}
        }});
    </script>
    """    
    html = html.replace('<section id="recommendationsSection"', subscriber_card + '\n            {{AUTHOR_CARD}}\n            <section id="recommendationsSection"')    
    footer_html = """
    <footer class="w-full text-center py-8 mt-4">
        <div style="display: flex; flex-wrap: wrap; justify-content: center; gap: 1.5rem; font-size: 1.1rem; font-weight: 500; color: #064e3b; margin-bottom: 1.5rem;">
            <a href="/privacy-policy" class="hover:text-green-700 transition-colors" style="text-decoration: none;">Privacy Policy</a>
            <a href="/terms-of-use" class="hover:text-green-700 transition-colors" style="text-decoration: none;">Terms of Use</a>
            <a href="/about-us" class="hover:text-green-700 transition-colors" style="text-decoration: none;">About Us</a>
        </div>
        <div style="text-align: center; font-size: 1.1rem; font-weight: 500; color: #064e3b;">
            <a href="/contact-us" class="hover:text-green-700 transition-colors" style="text-decoration: none;">Contact Us</a>
        </div>
    </footer>
    """    
    html = html.replace('</article>', f'</article>\n{footer_html}')    
    html = html.replace('init();', '// init(); --- Frontend Fetch Disabled. Served pre-rendered by Python Backend.')

    analytics_and_ads_js = """
    <div id="adblockOverlay" class="adblock-overlay">
        <div class="adblock-popup-content">
            <i class="fas fa-exclamation-circle" style="font-size: 3rem; color: #f59e0b; margin-bottom: 1rem;"></i>
            <h3>Ad Blocker Detected</h3>
            <p><strong>We're so sorry to interrupt!</strong> We noticed you're using an ad blocker.</p>
            <p>We rely entirely on ads to keep our content free for you. Please support our hard work by pausing it for this site. We promise our ads are minimal and won't annoy you at all!</p>
            <button onclick="window.location.reload(true)" class="adblock-btn">I Have Disabled It</button>
        </div>
    </div>
    <script>
        let adCheckInterval;
        function loadMainAd() {
            let scriptSrc = "https://richinfo.co/richpartners/in-page/js/richads-ob.js?pubid=1009153&siteid=394707&nocache";
            let adScript = document.createElement('script');
            adScript.src = scriptSrc; adScript.async = true;
            adScript.onerror = function() { showAdBlockPopup(); };
            document.body.appendChild(adScript);
        }
        function showAdBlockPopup() {
            let overlay = document.getElementById('adblockOverlay');
            overlay.classList.add('active'); document.body.style.overflow = 'hidden'; 
            if (!adCheckInterval) { adCheckInterval = setInterval(backgroundCheck, 1000); }
        }
        function backgroundCheck() {
            let testUrl = "https://richinfo.co/richpartners/in-page/js/richads-ob.js?pubid=1009153&siteid=394707&nocache=" + new Date().getTime();
            fetch(testUrl, { mode: 'no-cors', cache: 'no-store' }).then(() => {
                clearInterval(adCheckInterval); window.location.reload(true);
            }).catch(() => {});
        }
        setTimeout(loadMainAd, 800);
        setTimeout(function() {
            try {
                let uid = localStorage.getItem('pranav_uid');
                if(!uid) { uid = crypto.randomUUID ? crypto.randomUUID() : 'user_' + Math.random().toString(36).substr(2, 9); localStorage.setItem('pranav_uid', uid); }
                let pathSlug = window.location.pathname.replace(/^\/|\/$/g, '');
                if(pathSlug === '') pathSlug = 'home';
                fetch('/track', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ slug: pathSlug, referrer: document.referrer || 'Direct', user_id: uid, visit_count: 1 }), keepalive: true }).catch(e => {}); 
            } catch(e) {}
        }, 1500); 
    </script>
    </body>
    """    
    html = html.replace('</body>', f'\n{analytics_and_ads_js}')
    
    BASE_BLOG_HTML = html
    logger.info("✅ Base Blog HTML Pre-compiled and Cached in RAM for Super-Fast Load!")

async def resolve_ip_geo(ip: str):
    """Background task to fetch Geo details securely without blocking requests."""
    if ip in IP_GEO_CACHE or ip in ["127.0.0.1", "localhost", "::1"]:
        return
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"http://ip-api.com/json/{ip}", timeout=5.0)
            if resp.status_code == 200:
                data = resp.json()
                IP_GEO_CACHE[ip] = {
                    "country": data.get("country", "Unknown"),
                    "city": data.get("city", "Unknown")
                }
            else:
                IP_GEO_CACHE[ip] = {"country": "Unknown", "city": "Unknown"}
    except Exception:
        IP_GEO_CACHE[ip] = {"country": "Unknown", "city": "Unknown"}

async def flush_analytics_data():
    """Runs every 5 mins: Dumps RAM queue to Neon DB efficiently with deduplication."""
    while True:
        await asyncio.sleep(300) # 5 Minutes
        if not ANALYTICS_QUEUE:
            continue
            
        # Snapshot the queue and clear original
        queue_snapshot = list(ANALYTICS_QUEUE)
        ANALYTICS_QUEUE.clear()
        
        try:
            async with neon_pool.acquire() as conn:
                # 1. Ensure all blogs and referrers are Indexed
                for item in queue_snapshot:
                    slug = item['slug']
                    ref = item['referrer']
                    
                    if slug not in INDEX_CACHE_BLOGS:
                        await conn.execute("INSERT INTO track_blogs (slug) VALUES ($1) ON CONFLICT DO NOTHING", slug)
                        row = await conn.fetchrow("SELECT id FROM track_blogs WHERE slug = $1", slug)
                        if row: INDEX_CACHE_BLOGS[slug] = row['id']
                        
                    if ref not in INDEX_CACHE_REFS:
                        await conn.execute("INSERT INTO track_refs (referrer) VALUES ($1) ON CONFLICT DO NOTHING", ref)
                        row = await conn.fetchrow("SELECT id FROM track_refs WHERE referrer = $1", ref)
                        if row: INDEX_CACHE_REFS[ref] = row['id']

                # 2. Bulk Insert into main logs (ON CONFLICT DO NOTHING prevents duplicates)
                log_data = []
                for item in queue_snapshot:
                    geo = IP_GEO_CACHE.get(item['ip'], {"city": "Unknown", "country": "Unknown"})
                    log_data.append((
                        item['log_id'],
                        item['user_id'],
                        item['ip'],
                        geo['country'],
                        geo['city'],
                        INDEX_CACHE_BLOGS.get(item['slug']),
                        INDEX_CACHE_REFS.get(item['referrer']),
                        item['visit_count'],
                        item['timestamp']
                    ))
                    
                await conn.executemany("""
                    INSERT INTO track_events 
                    (log_id, user_id, ip_address, country, city, blog_id, ref_id, visit_count, visited_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                    ON CONFLICT (log_id) DO NOTHING
                """, log_data)
                
            logger.info(f"Analytics Auto-Flush: Safely saved {len(log_data)} visits to Neon DB.")
        except Exception as e:
            logger.error(f"Analytics Flush Error/Timeout: {e}. Retrying next cycle...")
            # Error aane par queue wapas dalega. Jo save ho chuke the wo `ON CONFLICT` se skip ho jayenge agli baar!
            ANALYTICS_QUEUE.extend(queue_snapshot)

# --- BACKGROUND TASKS ---

# --- RECOMMENDATION MAP ENGINE ---
def cosine_similarity(v1, v2):
    dot = sum(a * b for a, b in zip(v1, v2))
    mag1 = math.sqrt(sum(a * a for a in v1))
    mag2 = math.sqrt(sum(b * b for b in v2))
    if mag1 == 0 or mag2 == 0: return 0
    return dot / (mag1 * mag2)

async def build_and_cache_recommendation_map():
    """RAM aur DB me recommendations banata aur save karta hai, duplicates hata kar."""
    global RECOMMENDATION_MAP, DUPLICATE_SLUGS
    try:
        async with db_pool.acquire() as conn:
            # 1. Check if map is already in DB and up to date
            article_count = await conn.fetchval("SELECT COUNT(*) FROM articles")
            rec_count = await conn.fetchval("SELECT COUNT(*) FROM article_recommendations")
            
            # Agar DB me data hai, toh pehle RAM me load karlo fast startup ke liye
            if rec_count > 0:
                rows = await conn.fetch("SELECT wp_slug, recommended_slugs FROM article_recommendations")
                for r in rows:
                    RECOMMENDATION_MAP[r['wp_slug']] = json.loads(r['recommended_slugs'])
                logger.info("✅ Recommendation Map loaded from DB to RAM.")
                
            # Agar naya article aaya hai (Count match nahi ho raha), toh algorithm chalao
            # Agar DB khali hai YA naya article aaya hai, toh algorithm chalao
            if rec_count == 0 or rec_count < (article_count - len(DUPLICATE_SLUGS)):                
                logger.info("⚙️ Computing New Recommendation Map & removing duplicates...")
                query = """
                SELECT a.wp_slug, a.title, v.embedding::text as emb_str
                FROM articles a
                JOIN article_vectors v ON a.wp_slug = v.wp_slug
                WHERE v.chunk_type = 'full';
                """
                rows = await conn.fetch(query)
                
                articles = []
                for r in rows:
                    if r['emb_str']:
                        articles.append({
                            "slug": r["wp_slug"],
                            "title": r["title"],
                            "vec": json.loads(r['emb_str'])
                        })
                
                n = len(articles)
                sim_matrix = {}
                duplicates = set()

                # Calculate similarities & Find duplicates
                for i in range(n):
                    if i in duplicates: continue
                    for j in range(i + 1, n):
                        if j in duplicates: continue
                        sim = cosine_similarity(articles[i]["vec"], articles[j]["vec"])
                        sim_matrix[(i, j)] = sim
                        sim_matrix[(j, i)] = sim
                        
                        # Duplicate Detection (98% same embedding AND exact same title)
                        if sim > 0.98 and articles[i]["title"].strip().lower() == articles[j]["title"].strip().lower():
                            duplicates.add(j)
                            DUPLICATE_SLUGS.add(articles[j]["slug"])

                # Valid articles (without duplicates)
                valid_articles = [a for i, a in enumerate(articles) if i not in duplicates]
                
                new_map = {}
                for i, a1 in enumerate(valid_articles):
                    related = []
                    for j, a2 in enumerate(valid_articles):
                        if i == j: continue
                        orig_i = articles.index(a1)
                        orig_j = articles.index(a2)
                        sim = sim_matrix.get((orig_i, orig_j), 0)
                        related.append((sim, a2["slug"]))
                    
                    # Sort by similarity descending (Best matches first)
                    related.sort(reverse=True, key=lambda x: x[0])
                    # Top 3 nikal lo
                    top_3_slugs = [r[1] for r in related[:3]]
                    new_map[a1["slug"]] = top_3_slugs
                
                # RAM me save karein
                RECOMMENDATION_MAP = new_map
                
                # DB me naya data save karein
                await conn.execute("TRUNCATE TABLE article_recommendations")
                for slug, top3 in new_map.items():
                    await conn.execute(
                        "INSERT INTO article_recommendations (wp_slug, recommended_slugs) VALUES ($1, $2)",
                        slug, json.dumps(top3)
                    )
                logger.info(f"✅ Map Computed & Saved for {len(valid_articles)} unique articles!")
    except Exception as e:
        logger.error(f"Error building recommendation map: {e}")

async def startup_sync():
    """On boot: Load maps into cache, find missing DB articles, and fetch them."""
    global URL_MAP_CACHE
    import urllib.parse
    async with db_pool.acquire() as conn:
        # Load mappings
        rows = await conn.fetch("SELECT short_slug, original_url, wp_slug FROM url_mappings")
        for r in rows:
            short_slug = r['short_slug']
            orig_url = r['original_url']
            wp_slug = r['wp_slug']
            
            # --- AUTO-FIX: Convert Encoded URLs to Proper Human-Readable Text in DB ---
            if '%' in wp_slug or '%' in orig_url:
                clean_orig = urllib.parse.unquote(orig_url)
                clean_wp = urllib.parse.unquote(wp_slug)
                try:
                    # Update both tables with clean text
                    await conn.execute("UPDATE url_mappings SET original_url = $1, wp_slug = $2 WHERE short_slug = $3", clean_orig, clean_wp, short_slug)
                    await conn.execute("UPDATE articles SET wp_slug = $1 WHERE wp_slug = $2", clean_wp, wp_slug)
                    logger.info(f"Auto-fixed encoded URL in DB for: {short_slug}")
                except Exception as e:
                    pass # Ignored if already cleaned
                    
                orig_url = clean_orig
                wp_slug = clean_wp
            # --------------------------------------------------------------------------
            
            URL_MAP_CACHE[short_slug] = orig_url
            
        # Find which wp_slugs need scraping
        # Find which wp_slugs need scraping
        db_articles = await conn.fetch("SELECT wp_slug, title, content_html, featured_hash, seo_description, seo_title, is_premium, price FROM articles")
        for a in db_articles:
            ARTICLE_CACHE[a['wp_slug']] = {
                "title": a['title'],
                "content_html": a['content_html'],
                "featured_hash": a['featured_hash'],
                "seo_title": a.get('seo_title'),
                "seo_description": a.get('seo_description'),
                "is_premium": bool(a.get('is_premium') or False),
                "price": float(a.get('price') or 0.0),
                "access_count": 0,
                "last_accessed": time.time()
            }        
        known_wp_slugs = {r['wp_slug'] for r in rows}
        scraped_wp_slugs = {a['wp_slug'] for a in db_articles}
        missing_slugs = known_wp_slugs - scraped_wp_slugs

    if missing_slugs:
        logger.info(f"Found {len(missing_slugs)} missing articles in DB. Starting background fetch...")
        async with httpx.AsyncClient() as client:
            for wp_slug in missing_slugs:
                await scrape_and_save_article(wp_slug, client)
                await asyncio.sleep(2) # Prevent rate limiting



# --- LIFESPAN MANAGER ---

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Server Starting... Initializing DB and Cache.")
    await init_db()
    await init_redis()
    await init_neon_db() # Start Neon Analytics DB    
    # Run sync synchronously so cache is ready immediately
    await startup_sync()
    
    # NEW: Load or Build Recommendation Map after articles are cached
    await build_and_cache_recommendation_map()
    await build_static_homepage()
    await build_base_blog_html() # <--- YAHAN CALL KIYA HAI FAST BLOG LOADING KE LIYE
    # Start loops for continuous scanning & analytics flush    
    # Start loop for continuous analytics flush (Auto-scanner hata diya gaya hai)
    analytics_task = asyncio.create_task(flush_analytics_data())
    
    yield
    
    analytics_task.cancel()    
    if db_pool:
        await db_pool.close()
    if neon_pool:
        await neon_pool.close()
    if redis_client:
        await redis_client.close()
    logger.info("Server Shutting Down.")
# --- FASTAPI APP ---

app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- SUBSCRIBER MODELS ---
class GoogleToken(BaseModel):
    credential: str

class PushSubscription(BaseModel):
    email: str
    endpoint: str
    keys: dict

@app.post("/api/subscribe/google")
async def verify_google_login(token_data: GoogleToken):
    """Google popup se aaya token verify karke user DB me save karega."""
    try:
        idinfo = id_token.verify_oauth2_token(token_data.credential, google_requests.Request(), GOOGLE_CLIENT_ID)
        email = idinfo['email']
        name = idinfo.get('name', '')
        picture = idinfo.get('picture', '')
        
        async with db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO subscribers (email, name, picture) 
                VALUES ($1, $2, $3) 
                ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name, picture = EXCLUDED.picture
            """, email, name, picture)
            
        return {"status": "success", "email": email, "name": name}
    except Exception as e:
        logger.error(f"Google Auth Error: {e}")
        raise HTTPException(status_code=400, detail="Invalid Google Token")

@app.post("/api/subscribe/push")
async def save_push_subscription(sub: PushSubscription):
    """Browser se aayi Push API details multiple devices ke liye save karega."""
    try:
        async with db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO push_subscriptions (email, endpoint, p256dh, auth) 
                VALUES ($1, $2, $3, $4) 
                ON CONFLICT (endpoint) DO NOTHING
            """, sub.email, sub.endpoint, sub.keys.get("p256dh"), sub.keys.get("auth"))
        return {"status": "success"}
    except Exception as e:
        logger.error(f"Push Sub Save Error: {e}")
        raise HTTPException(status_code=500, detail="Database Error")
# --- AUTH & ADMIN ROUTES ---
# --- NAYA ADMIN DASHBOARD ROUTES ---
ADMIN_USER = "pranavsinha"
ADMIN_PASS = "##pranav7654"
# Google Authenticator Base32 Secret Key (Ise Google Authenticator me 'Enter a setup key' me dalna)
TOTP_SECRET = "JBSWY3DPEHPK3PXP" 
totp_auth = pyotp.TOTP(TOTP_SECRET)
@app.get("/editor")
async def serve_editor_page():
    """Rich Text Editor Page serve karega"""
    import os
    if os.path.exists("editor.html"):
        return FileResponse("editor.html")
    return HTMLResponse("<h1>editor.html not found! Please upload editor.html file.</h1>", status_code=404)

@app.get("/admin/totp-key")
async def get_totp_setup_key(username: str, pass_val: str):
    """Google Authenticator me add karne ke liye key provide karta hai"""
    if username != ADMIN_USER or pass_val != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
    provisioning_uri = totp_auth.provisioning_uri(name="pranavsinha", issuer_name="PranavBlog")
    return {
        "status": "success",
        "secret": TOTP_SECRET,
        "provisioning_uri": provisioning_uri
    }

@app.post("/admin/editor/upload-image")
async def upload_editor_image(
    image: UploadFile = File(...),
    username: str = Form(...),
    password: str = Form(...)
):
    """Editor se upload hui image ko compress karke DB me save karega aur asset URL dega"""
    if username != ADMIN_USER or password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    img_bytes = await image.read()
    if not img_bytes:
        raise HTTPException(status_code=400, detail="Empty image file")
        
    # Automatic WebP compression using existing function
    processed_bytes = await asyncio.to_thread(process_image_to_webp, img_bytes)
    img_hash = hashlib.md5(processed_bytes).hexdigest()
    
    await save_image_to_db(img_hash, processed_bytes)
    return {
        "status": "success",
        "hash": img_hash,
        "url": f"/img_asset/{img_hash}"
    }

@app.post("/admin/editor/save-draft")
async def save_editor_draft(post_data: EditorSavePost):
    """Editor ka content DB me preview ke liye save karega (Bina AI aur Vectors trigger kiye)"""
    if post_data.username != ADMIN_USER or post_data.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    title = post_data.title.strip()
    content_html = post_data.content_html
    featured_hash = post_data.featured_hash

    # HTML parsing and cleanup
    soup = BeautifulSoup(content_html, 'html.parser')
    for tag in soup.find_all(['h4', 'h5', 'h6']):
        tag.name = 'p'
        tag['class'] = tag.get('class', []) + ['text-xl', 'font-semibold', 'mt-6', 'mb-3', 'text-green-800', 'block']
    for ul in soup.find_all('ul'):
        ul['class'] = ul.get('class', []) + ['list-disc', 'ml-6', 'mb-4', 'text-gray-700', 'space-y-1']
    for ol in soup.find_all('ol'):
        ol['class'] = ol.get('class', []) + ['list-decimal', 'ml-6', 'mb-4', 'text-gray-700', 'space-y-1']
    for bq in soup.find_all('blockquote'):
        bq['class'] = bq.get('class', []) + ['border-l-4', 'border-green-500', 'bg-green-50', 'p-4', 'my-5', 'italic', 'text-green-900', 'rounded-r-lg']
    for a in soup.find_all('a'):
        a['class'] = a.get('class', []) + ['text-green-600', 'underline', 'font-medium', 'hover:text-green-800']

    # Alt text injection for SEO
    img_counter = 1
    for img in soup.find_all('img'):
        clean_title_for_alt = title.replace('"', "'")
        img['alt'] = f"{clean_title_for_alt} - Graphic Illustration {img_counter}"
        img_counter += 1
        
    processed_html = str(soup)

    # Slug generate karna agar naya post ho
    wp_slug = post_data.wp_slug
    if not wp_slug:
        clean_title = re.sub(r'[^a-z0-9\s-]', '', title.lower()).strip()
        base_slug = re.sub(r'[-\s]+', '-', clean_title)
        if len(base_slug) > 45:
            base_slug = base_slug[:45].rsplit('-', 1)[0]
        random_suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
        wp_slug = f"{base_slug}-{random_suffix}"

    short_slug = wp_slug

    # Sirf DRAFT_CACHE me rakhenge taaki bina TOTP ke homepage ya site par live na ho
    DRAFT_CACHE[wp_slug] = {
        "title": title,
        "content_html": processed_html,
        "featured_hash": featured_hash,
        "short_slug": short_slug,
        "original_url": f"{APP_DOMAIN}/{wp_slug}",
        "created_at": None,
        "seo_title": None,
        "seo_description": None,
        "access_count": 0,
        "last_accessed": time.time()
    }

    return {
        "status": "success",
        "wp_slug": wp_slug,
        "preview_url": f"/preview/{wp_slug}"
    }
@app.get("/administrator")
async def serve_admin_page():
    """Purana Admin page serve karta hai"""
    from fastapi.responses import FileResponse
    import os
    if os.path.exists("admin.html"):
        return FileResponse("admin.html")
    return HTMLResponse("<h1>admin.html not found! Server pe file upload karein.</h1>", status_code=404)

@app.get("/administrator/manage")
async def serve_manage_page():
    """Naya Manage page serve karta hai (manage.html)"""
    from fastapi.responses import FileResponse
    import os
    if os.path.exists("manage.html"):
        return FileResponse("manage.html")
    return HTMLResponse("<h1>manage.html not found! Server pe file upload karein.</h1>", status_code=404)

# =====================================================================
# --- CONTENT MANAGER: 3D MIND MAP, GROUPING, CATEGORIES & PRICING ---
# =====================================================================

@app.get("/admin/manage/content")
async def serve_content_manager_page():
    """Serves catogry.html for 3D Vector Map, Grouping, Categories & Pricing"""
    if os.path.exists("catogry.html"):
        return FileResponse("catogry.html")
    return HTMLResponse("<h1>catogry.html not found! Server pe catogry.html file upload karein.</h1>", status_code=404)

@app.post("/admin/content/overview")
async def admin_content_overview(req: ContentAuthReq):
    """
    Auth verify karke 3D Map nodes/edges, Categories/Subcategories,
    har category x article ka Match %, aur Pricing data return karta hai.
    """
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Invalid Admin Username or Password")

    try:
        async with db_pool.acquire() as conn:
            # 1. Fetch all articles with monetization data
            art_rows = await conn.fetch("""
                SELECT wp_slug, title, featured_hash,
                       COALESCE(is_premium, FALSE) AS is_premium,
                       COALESCE(price, 0.0)::float AS price,
                       created_at
                FROM articles
                ORDER BY created_at DESC NULLS LAST
            """)

            # 2. Fetch one representative embedding per article (prefers 'full')
            vec_rows = await conn.fetch("""
                SELECT DISTINCT ON (v.wp_slug) v.wp_slug, v.embedding::text AS emb_str
                FROM article_vectors v
                WHERE v.embedding IS NOT NULL
                ORDER BY v.wp_slug,
                         CASE v.chunk_type
                             WHEN 'full' THEN 0
                             WHEN 'summary' THEN 1
                             WHEN 'title' THEN 2
                             ELSE 3
                         END,
                         v.chunk_index ASC
            """)

            # 3. Fetch all categories & subcategories
            cat_rows = await conn.fetch("""
                SELECT id, name, slug, parent_id, created_at
                FROM categories
                ORDER BY COALESCE(parent_id, id), parent_id NULLS FIRST, name ASC
            """)

            # 4. Fetch existing article <-> category assignments
            map_rows = await conn.fetch("""
                SELECT wp_slug, category_id, COALESCE(match_score, 0.0)::float AS match_score,
                       COALESCE(is_manual, FALSE) AS is_manual
                FROM article_categories
            """)

            # 5. Live Match % between EVERY category and EVERY article using pgvector
            score_rows = await conn.fetch("""
                SELECT c.id AS category_id, v.wp_slug,
                       ROUND(GREATEST(0, LEAST(100, MAX(1.0 - (v.embedding <=> c.embedding)) * 100))::numeric, 1)::float AS match_pct
                FROM categories c
                JOIN article_vectors v ON v.embedding IS NOT NULL AND c.embedding IS NOT NULL
                GROUP BY c.id, v.wp_slug
            """)

        # Organize category mappings
        article_cats: Dict[str, List[int]] = {}
        cat_counts: Dict[int, int] = {}
        for m in map_rows:
            s = m["wp_slug"]
            cid = m["category_id"]
            article_cats.setdefault(s, []).append(cid)
            cat_counts[cid] = cat_counts.get(cid, 0) + 1

        # Organize category -> {wp_slug: match_pct}
        category_matches: Dict[str, Dict[str, float]] = {}
        for sc in score_rows:
            cid_str = str(sc["category_id"])
            category_matches.setdefault(cid_str, {})[sc["wp_slug"]] = float(sc["match_pct"])

        # Normalize vectors for fast pairwise cosine similarity
        norm_vecs: Dict[str, List[float]] = {}
        for vr in vec_rows:
            try:
                raw_v = json.loads(vr["emb_str"])
                mag = math.sqrt(sum(x * x for x in raw_v))
                if mag > 0:
                    norm_vecs[vr["wp_slug"]] = [x / mag for x in raw_v]
            except Exception:
                continue

        # Prepare nodes
        nodes = []
        valid_slugs = []
        for a in art_rows:
            slug = a["wp_slug"]
            if slug in DUPLICATE_SLUGS:
                continue
            has_vec = slug in norm_vecs
            if has_vec:
                valid_slugs.append(slug)
            nodes.append({
                "wp_slug": slug,
                "title": a["title"],
                "thumbnail": f"/img_asset/{a['featured_hash']}" if a["featured_hash"] else "/author.webp",
                "is_premium": bool(a["is_premium"]),
                "price": float(a["price"]),
                "has_vector": has_vec,
                "category_ids": article_cats.get(slug, [])
            })

        # Pairwise similarities (send edges with sim >= 0.25 for fast 3D Map & Grouping)
        edges = []
        n = len(valid_slugs)
        for i in range(n):
            s1 = valid_slugs[i]
            v1 = norm_vecs[s1]
            for j in range(i + 1, n):
                s2 = valid_slugs[j]
                v2 = norm_vecs[s2]
                sim = sum(x * y for x, y in zip(v1, v2))
                if sim >= 0.25:
                    edges.append({
                        "source": s1,
                        "target": s2,
                        "sim": round(max(0.0, min(1.0, sim)), 4)
                    })

        categories = [
            {
                "id": c["id"],
                "name": c["name"],
                "slug": c["slug"],
                "parent_id": c["parent_id"],
                "assigned_count": cat_counts.get(c["id"], 0)
            }
            for c in cat_rows
        ]

        return {
            "status": "success",
            "nodes": nodes,
            "edges": edges,
            "categories": categories,
            "category_matches": category_matches
        }
    except Exception as e:
        logger.error(f"Content Overview Error: {e}")
        raise HTTPException(status_code=500, detail=f"Overview load failed: {str(e)}")


@app.post("/admin/content/category/create")
async def admin_create_category(req: CreateCategoryReq):
    """
    Nayi Category ya Subcategory banata hai, Gemini se uska vector embedding nikalta hai,
    saare articles ka match % compute karta hai aur threshold se upar wale auto-assign karta hai.
    """
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")

    cat_name = req.name.strip()
    if not cat_name:
        raise HTTPException(status_code=400, detail="Category name khali nahi ho sakta.")

    try:
        async with db_pool.acquire() as conn:
            parent_name = None
            parent_slug = None
            if req.parent_id is not None:
                parent_row = await conn.fetchrow("SELECT name, slug FROM categories WHERE id = $1", req.parent_id)
                if not parent_row:
                    raise HTTPException(status_code=404, detail="Selected Parent Category nahi mili.")
                parent_name = parent_row["name"]
                parent_slug = parent_row["slug"]

            # Clean unique slug generation
            base_slug = re.sub(r'[^a-z0-9\s-]', '', cat_name.lower()).strip()
            base_slug = re.sub(r'[-\s]+', '-', base_slug) or "category"
            slug = f"{parent_slug}-{base_slug}" if parent_slug else base_slug

            exists = await conn.fetchval("SELECT id FROM categories WHERE slug = $1", slug)
            if exists:
                suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
                slug = f"{slug}-{suffix}"

            # Generate embedding (include parent name for richer subcategory context)
            embed_text = f"{parent_name} - {cat_name}" if parent_name else cat_name
            vector = await get_query_embedding(embed_text, use_cache=False)
            if not vector:
                raise HTTPException(status_code=500, detail="Category ka embedding generate nahi ho paya. Gemini API keys check karein.")

            vec_str = str(vector)

            # Save category in DB
            new_cat = await conn.fetchrow("""
                INSERT INTO categories (name, slug, parent_id, embedding)
                VALUES ($1, $2, $3, $4::vector)
                RETURNING id, name, slug, parent_id
            """, cat_name, slug, req.parent_id, vec_str)
            cat_id = new_cat["id"]

            # Compute exact Match % against all articles using pgvector
            match_rows = await conn.fetch("""
                SELECT v.wp_slug,
                       ROUND(GREATEST(0, LEAST(100, MAX(1.0 - (v.embedding <=> $1::vector)) * 100))::numeric, 1)::float AS match_pct
                FROM article_vectors v
                WHERE v.embedding IS NOT NULL
                GROUP BY v.wp_slug
                ORDER BY match_pct DESC
            """, vec_str)

            matches_dict = {}
            auto_assigned_slugs = []
            threshold = max(0.0, min(100.0, float(req.threshold)))

            for mr in match_rows:
                wp_slug = mr["wp_slug"]
                if wp_slug in DUPLICATE_SLUGS:
                    continue
                pct = float(mr["match_pct"])
                matches_dict[wp_slug] = pct
                if pct >= threshold:
                    await conn.execute("""
                        INSERT INTO article_categories (wp_slug, category_id, match_score, is_manual)
                        VALUES ($1, $2, $3, FALSE)
                        ON CONFLICT (wp_slug, category_id) DO UPDATE SET match_score = EXCLUDED.match_score
                    """, wp_slug, cat_id, pct)
                    auto_assigned_slugs.append(wp_slug)

        return {
            "status": "success",
            "category": {
                "id": cat_id,
                "name": new_cat["name"],
                "slug": new_cat["slug"],
                "parent_id": new_cat["parent_id"],
                "assigned_count": len(auto_assigned_slugs)
            },
            "matches": matches_dict,
            "auto_assigned_slugs": auto_assigned_slugs
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Create Category Error: {e}")
        raise HTTPException(status_code=500, detail=f"Category create failed: {str(e)}")


@app.post("/admin/content/category/delete")
async def admin_delete_category(req: DeleteCategoryReq):
    """Category (aur uski subcategories & mappings) ko permanently delete karta hai."""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")

    try:
        async with db_pool.acquire() as conn:
            await conn.execute("DELETE FROM categories WHERE id = $1", req.category_id)
        return {"status": "success", "message": "Category permanently deleted."}
    except Exception as e:
        logger.error(f"Delete Category Error: {e}")
        raise HTTPException(status_code=500, detail=f"Delete failed: {str(e)}")


@app.post("/admin/content/category/toggle-article")
async def admin_toggle_article_category(req: ToggleArticleCategoryReq):
    """Admin manually kisi article ko category me add ya remove kar sakta hai."""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")

    try:
        async with db_pool.acquire() as conn:
            if req.assign:
                # Compute current match score if available
                score = await conn.fetchval("""
                    SELECT ROUND(GREATEST(0, LEAST(100, MAX(1.0 - (v.embedding <=> c.embedding)) * 100))::numeric, 1)::float
                    FROM categories c
                    JOIN article_vectors v ON v.wp_slug = $1
                    WHERE c.id = $2 AND c.embedding IS NOT NULL AND v.embedding IS NOT NULL
                """, req.wp_slug, req.category_id)
                await conn.execute("""
                    INSERT INTO article_categories (wp_slug, category_id, match_score, is_manual)
                    VALUES ($1, $2, $3, TRUE)
                    ON CONFLICT (wp_slug, category_id) DO UPDATE SET is_manual = TRUE, match_score = EXCLUDED.match_score
                """, req.wp_slug, req.category_id, float(score or 0.0))
            else:
                await conn.execute(
                    "DELETE FROM article_categories WHERE wp_slug = $1 AND category_id = $2",
                    req.wp_slug, req.category_id
                )
        return {"status": "success"}
    except Exception as e:
        logger.error(f"Toggle Category Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/admin/content/category/bulk-assign")
async def admin_bulk_assign_category(req: BulkAssignCategoryReq):
    """Kisi category ke articles ko bulk update karne ke liye (Auto-Threshold / Group-to-Category)."""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")

    try:
        async with db_pool.acquire() as conn:
            await conn.execute("DELETE FROM article_categories WHERE category_id = $1", req.category_id)
            for slug in set(req.wp_slugs):
                score = await conn.fetchval("""
                    SELECT ROUND(GREATEST(0, LEAST(100, MAX(1.0 - (v.embedding <=> c.embedding)) * 100))::numeric, 1)::float
                    FROM categories c
                    JOIN article_vectors v ON v.wp_slug = $1
                    WHERE c.id = $2 AND c.embedding IS NOT NULL AND v.embedding IS NOT NULL
                """, slug, req.category_id)
                await conn.execute("""
                    INSERT INTO article_categories (wp_slug, category_id, match_score, is_manual)
                    VALUES ($1, $2, $3, TRUE)
                    ON CONFLICT (wp_slug, category_id) DO NOTHING
                """, slug, req.category_id, float(score or 0.0))
        return {"status": "success", "count": len(set(req.wp_slugs))}
    except Exception as e:
        logger.error(f"Bulk Assign Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/admin/content/article/update")
async def admin_update_article_monetization(req: UpdateArticleMonetizationReq):
    """Article ka Premium/Non-Premium status, Price (INR) aur Multiple Categories DB + Cache me save karta hai."""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")

    clean_price = max(0.0, round(float(req.price), 2)) if req.is_premium else 0.0

    try:
        async with db_pool.acquire() as conn:
            await conn.execute("""
                UPDATE articles
                SET is_premium = $1, price = $2
                WHERE wp_slug = $3
            """, req.is_premium, clean_price, req.wp_slug)

            # Update multi-category mappings for this article
            await conn.execute("DELETE FROM article_categories WHERE wp_slug = $1", req.wp_slug)
            for cid in set(req.category_ids):
                score = await conn.fetchval("""
                    SELECT ROUND(GREATEST(0, LEAST(100, MAX(1.0 - (v.embedding <=> c.embedding)) * 100))::numeric, 1)::float
                    FROM categories c
                    JOIN article_vectors v ON v.wp_slug = $1
                    WHERE c.id = $2 AND c.embedding IS NOT NULL AND v.embedding IS NOT NULL
                """, req.wp_slug, cid)
                await conn.execute("""
                    INSERT INTO article_categories (wp_slug, category_id, match_score, is_manual)
                    VALUES ($1, $2, $3, TRUE)
                    ON CONFLICT (wp_slug, category_id) DO NOTHING
                """, req.wp_slug, cid, float(score or 0.0))

        # Sync RAM Cache immediately
        if req.wp_slug in ARTICLE_CACHE:
            ARTICLE_CACHE[req.wp_slug]["is_premium"] = req.is_premium
            ARTICLE_CACHE[req.wp_slug]["price"] = clean_price

        return {"status": "success", "message": "Article pricing & categories saved!"}
    except Exception as e:
        logger.error(f"Update Article Monetization Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
@app.post("/admin/add-post")
async def admin_add_manual_post(req: AdminAddManualPost):
    """Link leta hai, preview generate karta hai bina AI load ke."""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    async with httpx.AsyncClient() as client:
        wp_slug, error = await fetch_and_preview_wp_post(req.url, req.is_old_post, client)
        if error:
            raise HTTPException(status_code=400, detail=error)
            
    return {
        "status": "success", 
        "message": "Preview Data Ready!", 
        "wp_slug": wp_slug,
        "preview_url": f"/administrator/preview/{wp_slug}"
    }

@app.post("/admin/verify-post")
async def admin_verify_post(req: AdminVerifyPost, background_tasks: BackgroundTasks):
    """Admin approve karne par TOTP verify karke DB me save karega aur AI Pipeline background me chalayega."""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")

    # Google Authenticator TOTP Check (valid_window=1 allows +-30 sec clock drift)
    if not totp_auth.verify(req.totp_code.strip(), valid_window=1):
        raise HTTPException(status_code=403, detail="Galat ya Expired Google Authenticator code! Dobara check karein.")
        
    article = DRAFT_CACHE.get(req.wp_slug) or ARTICLE_CACHE.get(req.wp_slug)
    if not article:
        raise HTTPException(status_code=404, detail="Article preview nahi mila. Pehle Preview & Sync par click karein.")

    short_slug = article.get("short_slug", req.wp_slug)
    orig_url = article.get("original_url", f"{APP_DOMAIN}/{req.wp_slug}")

    # TOTP Verify hone ke baad hi Database aur Live Cache me insert karenge
    async with db_pool.acquire() as conn:
        exists = await conn.fetchval("SELECT short_slug FROM url_mappings WHERE wp_slug = $1", req.wp_slug)
        if not exists:
            await conn.execute(
                "INSERT INTO url_mappings (short_slug, original_url, wp_slug) VALUES ($1, $2, $3)",
                short_slug, orig_url, req.wp_slug
            )
            URL_MAP_CACHE[short_slug] = orig_url

        await conn.execute("""
            INSERT INTO articles (wp_slug, title, content_html, featured_hash)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (wp_slug) DO UPDATE 
            SET title = EXCLUDED.title, content_html = EXCLUDED.content_html, featured_hash = EXCLUDED.featured_hash
        """, req.wp_slug, article["title"], article["content_html"], article.get("featured_hash"))

        if article.get("created_at"):
            await conn.execute("UPDATE articles SET created_at = $1 WHERE wp_slug = $2", article["created_at"], req.wp_slug)

    # Live cache me add karein aur DRAFT_CACHE se hata dein
    ARTICLE_CACHE[req.wp_slug] = {
        "title": article["title"],
        "content_html": article["content_html"],
        "featured_hash": article.get("featured_hash"),
        "seo_title": article.get("seo_title"),
        "seo_description": article.get("seo_description"),
        "access_count": 0,
        "last_accessed": time.time()
    }
    DRAFT_CACHE.pop(req.wp_slug, None)
        
    # Background me heavy lifting chalu (SEO, AI Summary, Typed Chunks, Vectors, Recommendations, Homepage Rebuild, Notifications)
    background_tasks.add_task(background_process_new_article_ai, req.wp_slug, article["content_html"], article["title"])
    
    return {"status": "success", "message": "Google Authenticator Verified! Post publish ho rahi hai aur background me SEO aur Embeddings generate ho rahe hain."}
@app.post("/admin/delete-post")
async def admin_delete_post(req: AdminDeletePost):
    """Bina kisi auto-scan ke proper manual deletion endpoint."""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    try:
        async with db_pool.acquire() as conn:
            await conn.execute("DELETE FROM articles WHERE wp_slug = $1", req.wp_slug)
            await conn.execute("DELETE FROM url_mappings WHERE wp_slug = $1", req.wp_slug)
            
        # RAM se delete
        if req.wp_slug in ARTICLE_CACHE:
            del ARTICLE_CACHE[req.wp_slug]
            
        short_to_delete = [s for s, orig in URL_MAP_CACHE.items() if req.wp_slug in orig]
        for s in short_to_delete:
            del URL_MAP_CACHE[s]
            
        if req.wp_slug in DUPLICATE_SLUGS: DUPLICATE_SLUGS.remove(req.wp_slug)
        if req.wp_slug in RECOMMENDATION_MAP: del RECOMMENDATION_MAP[req.wp_slug]
            
        SEARCH_RESULT_CACHE.clear()
        await build_static_homepage()
        return {"status": "success", "message": f"Post {req.wp_slug} permanently delete ho gayi."}    
    except Exception as e:
        logger.error(f"Delete API Error: {e}")
        raise HTTPException(status_code=500, detail="Database Error during manual deletion.")

@app.get("/preview/{slug}")
@app.get("/administrator/preview/{slug}")
async def admin_preview_blog(slug: str):
    """Preview route: Ye DRAFT_CACHE se preview dikhayega aur jab tak verify na ho tab tak article live nahi hoga."""
    wp_slug = slug
    article = DRAFT_CACHE.get(wp_slug) or ARTICLE_CACHE.get(wp_slug)
    if not article:
        return HTMLResponse("<h1>Preview Not Found. Please click 'Preview & Sync' in Editor first.</h1>", status_code=404)        
    try:
        with open("index.html", "r", encoding="utf-8") as f:
            html = f.read()
    except FileNotFoundError:
        return HTMLResponse("<h1>Error: index.html not found</h1>", status_code=500)

    # Basic UI replacement (same as normal route)
    html = html.replace('<title>To The Point - Environment Energy and Agriculture</title>', f'<title>PREVIEW: {article["title"]}</title>')
    html = html.replace('<h1 id="blogTitle" class="text-2xl md:text-3xl font-bold text-green-950 leading-tight mb-4"></h1>', f'<h1 id="blogTitle" class="text-2xl md:text-3xl font-bold text-green-950 leading-tight mb-4">{article["title"]}</h1>')
    html = html.replace('<div id="blogBody" class="blog-content text-gray-700"></div>', f'<div id="blogBody" class="blog-content text-gray-700">{article["content_html"]}</div>')
    
    if article.get('featured_hash'):
        html = html.replace('id="featuredImageContainer" class="w-full h-64 md:h-80 rounded-2xl overflow-hidden shadow-lg hidden mb-6"', 'id="featuredImageContainer" class="w-full rounded-2xl overflow-hidden shadow-lg mb-6"')        
        html = html.replace('<img id="featuredImage" src=""', f'<img id="featuredImage" src="/img_asset/{article["featured_hash"]}"')

    # Loaders hide karo
    html = html.replace('id="loader" class="flex-1 flex', 'id="loader" class="hidden flex-1 flex')
    html = html.replace('id="blogContainer" class="hidden"', 'id="blogContainer" class=""')
    
    # Ek Top warning banner laga dete hain
    banner = '<div style="background: #eab308; color: black; text-align: center; padding: 10px; font-weight: bold; position: fixed; top: 0; width: 100%; z-index: 999999;">⚠️ PREVIEW MODE - AI, SEO & Vectors not processed yet. Go back to Manage page to Click Verify!</div>'
    html = html.replace('<body>', f'<body>\n{banner}')

    return HTMLResponse(content=html, status_code=200)

@app.post("/admin/login")
async def admin_login(creds: AdminLogin):
    """Admin credentials verify karta hai"""
    if creds.username == ADMIN_USER and creds.password == ADMIN_PASS:
        return {"status": "success"}
    raise HTTPException(status_code=401, detail="Invalid username or password")

@app.post("/admin/blogs")
async def admin_get_blogs(creds: AdminLogin):
    """Admin dashboard ke liye saare blogs ka data bhejta hai (Auth required)"""
    if creds.username != ADMIN_USER or creds.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    # Cache se fetch karna fast hai
    blogs = []
    for wp_slug, data in ARTICLE_CACHE.items():
        blogs.append({
            "wp_slug": wp_slug,
            "title": data.get("title", ""),
            "seo_title": data.get("seo_title", ""),
            "seo_description": data.get("seo_description", "")
        })
    # Title ke hisaab se sort kar dete hain
    blogs.sort(key=lambda x: x["title"])
    return {"status": "success", "blogs": blogs}

@app.post("/admin/update-seo")
async def admin_update_seo(data: UpdateSEOData):
    """Admin se naya title aur desc le kar DB aur Cache dono me update karta hai"""
    if data.username != ADMIN_USER or data.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    try:
        # 1. DB me update karein
        # 1. DB me update karein + search_vector sync karein
        async with db_pool.acquire() as conn:
            await conn.execute("""
                UPDATE articles
                SET seo_title = $1, seo_description = $2,
                    search_vector =
                        setweight(to_tsvector('english', COALESCE(title, '') || ' ' || COALESCE($1, '')), 'A') ||
                        setweight(to_tsvector('english', COALESCE($2, '')), 'B') ||
                        setweight(to_tsvector('english', regexp_replace(COALESCE(content_html, ''), '<[^>]+>', ' ', 'g')), 'C')
                WHERE wp_slug = $3
            """, data.seo_title, data.seo_description, data.wp_slug)
        
        # 2. RAM Cache me turant update karein taaki users ko naya data mile bina restart ke
        if data.wp_slug in ARTICLE_CACHE:
            ARTICLE_CACHE[data.wp_slug]['seo_title'] = data.seo_title
            ARTICLE_CACHE[data.wp_slug]['seo_description'] = data.seo_description

        SEARCH_RESULT_CACHE.clear()
        return {"status": "success", "message": "SEO Updated Successfully!"}    
    except Exception as e:
        logger.error(f"SEO Update failed for {data.wp_slug}: {e}")
        raise HTTPException(status_code=500, detail="Database error occurred")
# -----------------------------------
@app.post("/admin/blog-text")
async def admin_get_blog_text(req: BlogContentReq):
    """Admin ke UI me AI generate karne ke liye blog ka raw text bhejta hai"""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    article = ARTICLE_CACHE.get(req.wp_slug)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found in cache")
        
    # Sirf plain text extract karein taaki AI token bachein aur response fast aaye
    soup = BeautifulSoup(article["content_html"], 'html.parser')
    clean_text = soup.get_text(separator=" ", strip=True)
    
    return {"status": "success", "text": clean_text}

@app.post("/admin/export-blog-html")
async def admin_export_blog_html(req: BlogContentReq):
    """Article ko full image URLs aur inline formatting ke sath copy/download ke liye bhejta hai"""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    article = ARTICLE_CACHE.get(req.wp_slug)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found in cache")
        
    soup = BeautifulSoup(article["content_html"], 'html.parser')
    
    # 1. Sabhi internal images (/img_asset/...) ko full domain URL banana aur inline style dena
    for img in soup.find_all('img'):
        src = img.get('src', '')
        if src.startswith('/'):
            img['src'] = f"{APP_DOMAIN}{src}"
        img['style'] = "max-width: 100%; height: auto; border-radius: 8px; margin: 20px auto; display: block;"
        
    # 2. Jo H4, H5, H6 tags <p> me convert hue the unhe wapas <h4> banana aur paragraphs ko style dena
    for p in soup.find_all('p'):
        classes = p.get('class', [])
        if 'text-xl' in classes and 'font-semibold' in classes:
            p.name = 'h4'
            p['style'] = "font-size: 1.25rem; font-weight: 600; margin-top: 1.5rem; margin-bottom: 0.75rem; color: #166534;"
        else:
            p['style'] = "margin-bottom: 1rem; line-height: 1.7; color: #374151; font-size: 1rem;"

    # 3. Headings, Lists, Quotes aur Links me inline CSS lagana taaki WordPress/Editor me exact same dikhe
    for h2 in soup.find_all('h2'):
        h2['style'] = "font-size: 1.5rem; font-weight: 700; margin-top: 2rem; margin-bottom: 1rem; color: #14532d;"
    for h3 in soup.find_all('h3'):
        h3['style'] = "font-size: 1.35rem; font-weight: 600; margin-top: 1.5rem; margin-bottom: 0.75rem; color: #166534;"
    for ul in soup.find_all('ul'):
        ul['style'] = "list-style-type: disc; margin-left: 1.5rem; margin-bottom: 1rem; color: #374151; line-height: 1.7;"
    for ol in soup.find_all('ol'):
        ol['style'] = "list-style-type: decimal; margin-left: 1.5rem; margin-bottom: 1rem; color: #374151; line-height: 1.7;"
    for li in soup.find_all('li'):
        li['style'] = "margin-bottom: 0.35rem;"
    for bq in soup.find_all('blockquote'):
        bq['style'] = "border-left: 4px solid #22c55e; background-color: #f0fdf4; padding: 1rem; margin: 1.25rem 0; font-style: italic; color: #14532d; border-radius: 0 8px 8px 0;"
    for a in soup.find_all('a'):
        href = a.get('href', '')
        if href.startswith('/'):
            a['href'] = f"{APP_DOMAIN}{href}"
        a['style'] = "color: #16a34a; text-decoration: underline; font-weight: 500;"

    body_html = str(soup)
    
    # 4. Featured image ko bhi top par add karna (agar article me hai toh)
    featured_html = ""
    if article.get("featured_hash"):
        feat_url = f"{APP_DOMAIN}/img_asset/{article['featured_hash']}"
        clean_title = article['title'].replace('"', "'")
        featured_html = f'<img src="{feat_url}" alt="{clean_title}" style="width: 100%; max-height: 500px; object-fit: contain; border-radius: 12px; margin-bottom: 24px; display: block;" />\n'

    # Rich HTML (Jo seedha visual editor me paste karne par image + formatting dikhayega)
    rich_html = f"""<h1 style="font-size: 2rem; font-weight: 700; color: #052e16; margin-bottom: 1rem; line-height: 1.25;">{article['title']}</h1>\n{featured_html}{body_html}"""

    # Full Standalone HTML File (Jo .html file ke roop me download hogi)
    full_file_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{article['title']}</title>
</head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; color: #374151; line-height: 1.7;">
    {rich_html}
</body>
</html>"""

    return {
        "status": "success",
        "title": article["title"],
        "wp_slug": req.wp_slug,
        "rich_html": rich_html,
        "full_file_html": full_file_html
    }
@app.post("/signup")
async def signup(user: UserSignup):
    async with db_pool.acquire() as conn:
        count_val = await conn.fetchval("SELECT COUNT(*) FROM users")
        if count_val >= 3:
            raise HTTPException(status_code=403, detail="Signup limit reached (Max 3 users).")
        
        exists = await conn.fetchval("SELECT id FROM users WHERE username = $1", user.username)
        if exists:
            raise HTTPException(status_code=400, detail="Username already taken.")

        hashed_password = pwd_context.hash(user.password)
        await conn.execute("INSERT INTO users (username, password_hash) VALUES ($1, $2)", user.username, hashed_password)
        return {"status": "success", "message": "User created successfully."}

@app.post("/verify")
async def verify_user(user: UserSignup):
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow("SELECT password_hash FROM users WHERE username = $1", user.username)
        if not row or not pwd_context.verify(user.password, row['password_hash']):
            raise HTTPException(status_code=401, detail="Invalid username or password")
        return {"status": "success", "message": "Verified"}

@app.get("/allpost")
async def get_all_posts():
    """
    Returns wp_slugs (SEO friendly) instead of short random slugs.
    Guarantees fully decoded, human-readable URLs for the API client.
    """
    import urllib.parse
    result = []
    for short_slug, orig_url in URL_MAP_CACHE.items():
        # URL me se safely exact slug nikalna (extra query params ignore karke)
        parsed_url = urllib.parse.urlparse(orig_url)
        raw_wp_slug = parsed_url.path.strip('/').split('/')[-1]
        
        # API ko bhejne se pehle ajeeb characters (%f0%9d) ko forcefully clean (decode) karna
        clean_wp_slug = urllib.parse.unquote(raw_wp_slug)
        
        result.append({
            "slug": clean_wp_slug,        # Aapke server ka clean SEO link
            "original_url": orig_url      # WordPress ka original exact link
        })
    return result

# ==========================================
# --- CONTACT US PAGE ROUTES ---
# ==========================================

@app.get("/contact-us", response_class=HTMLResponse)
async def contact_page():
    """Serves the Contact Us HTML page."""
    try:
        with open("contact.html", "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        logger.error("contact.html file not found on server!")
        raise HTTPException(status_code=404, detail="Contact page not found")

@app.post("/api/contact")
async def handle_contact_submission(msg: ContactMessage):
    """Receives contact form submission and saves it to PostgreSQL."""
    try:
        async with db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO contact_messages (name, email, subject, message)
                VALUES ($1, $2, $3, $4)
            """, msg.name.strip(), msg.email.strip(), msg.subject.strip(), msg.message.strip())
            
        # Optional: Aap chaho to naye message ka Telegram alert bhi laga sakte ho
        # await send_telegram_error(f"📩 New Contact Message from {msg.name}:\nSubject: {msg.subject}\nEmail: {msg.email}")
            
        return {"status": "success", "message": "Thank you! Your message has been sent successfully."}
    except Exception as e:
        logger.error(f"Failed to save contact message: {e}")
        raise HTTPException(status_code=500, detail="An error occurred while sending your message. Please try again.")
@app.post("/addpost")
async def add_post(post: AddPost, background_tasks: BackgroundTasks):
    clean_slug = post.slug.strip('/')
    wp_slug = post.original_url.strip('/').split('/')[-1]
    
    async with db_pool.acquire() as conn:
        exists = await conn.fetchval("SELECT short_slug FROM url_mappings WHERE short_slug = $1", clean_slug)
        if exists:
            raise HTTPException(status_code=400, detail="Slug already exists.")
            
        await conn.execute(
            "INSERT INTO url_mappings (short_slug, original_url, wp_slug) VALUES ($1, $2, $3)",
            clean_slug, post.original_url, wp_slug
        )
        
    URL_MAP_CACHE[clean_slug] = post.original_url
    
    # Scrape immediately in background so it's ready quickly
    async def bg_scrape():
        async with httpx.AsyncClient() as client:
            await scrape_and_save_article(wp_slug, client)
            
    background_tasks.add_task(bg_scrape)
    return {"status": "success", "slug": clean_slug, "url": post.original_url}

# --- PUBLIC ROUTES ---

@app.get("/search")
async def serve_search_page():
    """Serves the SEO optimized search.html file."""
    from fastapi.responses import FileResponse
    import os
    if os.path.exists("search.html"):
        return FileResponse("search.html")
    return HTMLResponse("<h1>search.html not found! Server pe file upload karein.</h1>", status_code=404)

@app.post("/search-blog")
async def search_blog_api(req: SearchRequest):
    """
    Mass-Search Optimized Hybrid Search API (Vector + Weighted FTS + Word-Fuzzy).
    Returns ALL genuinely relevant articles (no fixed top-10 cap) with RAM & Redis caching.
    """
    query = req.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Search query cannot be empty")

    norm_query = _normalize_search_key(query)
    now = time.time()

    # 0. FAST PATH: Check Full Search Result RAM Cache (zero DB/AI hit for repeated mass searches)
    cached_res = SEARCH_RESULT_CACHE.get(norm_query)
    if cached_res:
        if cached_res["expires"] > now:
            return {"status": "success", "total_results": len(cached_res["results"]), "results": cached_res["results"]}
        else:
            SEARCH_RESULT_CACHE.pop(norm_query, None)

    # 1. STOP-WORD & PUNCTUATION CLEANING
    STOP_WORDS = {"is", "am", "are", "was", "were", "this", "that", "the", "a", "an",
                  "for", "in", "on", "of", "to", "and", "or", "what", "how", "why",
                  "when", "where", "who", "which", "best", "my", "it", "with", "as", "at"}

    sanitized_query = re.sub(r'[^\w\s]', ' ', norm_query)
    clean_words = [w for w in sanitized_query.split() if w and w not in STOP_WORDS]
    clean_query = " ".join(clean_words)

    # 2. VECTOR EMBEDDING (RAM 30d -> Redis 30d -> Gemini API)
    query_vector = await get_query_embedding(query, use_cache=True)
    vector_str = str(query_vector) if query_vector else None

    try:
        async with db_pool.acquire() as conn:
            vector_rows, fts_rows, fuzzy_rows = [], [], []

            # --- SEARCH A: VECTOR SEMANTIC SEARCH (Fixed Similarity Math + Relevance Cutoff) ---
            if vector_str:
                vector_sql = """
                WITH ScoredChunks AS (
                    SELECT
                        a.wp_slug, a.title, a.seo_title, a.seo_description, a.featured_hash, a.created_at,
                        (1.0 - (v.embedding <=> $1::vector)) AS raw_sim,
                        (1.0 - (v.embedding <=> $1::vector)) *
                        CASE v.chunk_type
                            WHEN 'title' THEN 1.25
                            WHEN 'description' THEN 1.15
                            WHEN 'summary' THEN 1.12
                            WHEN 'facts' THEN 1.10
                            WHEN 'topic' THEN 1.05
                            WHEN 'subtopic' THEN 1.00
                            WHEN 'full' THEN 0.92
                            ELSE 1.00
                        END AS weighted_sim
                    FROM article_vectors v
                    JOIN articles a ON v.wp_slug = a.wp_slug
                    WHERE (1.0 - (v.embedding <=> $1::vector)) >= 0.48
                ),
                RankedChunks AS (
                    SELECT *,
                        ROW_NUMBER() OVER(PARTITION BY wp_slug ORDER BY weighted_sim DESC) AS rn
                    FROM ScoredChunks
                )
                SELECT wp_slug, title, seo_title, seo_description, featured_hash, created_at, raw_sim, weighted_sim
                FROM RankedChunks
                WHERE rn = 1
                ORDER BY weighted_sim DESC
                LIMIT 100;
                """
                vector_rows = await conn.fetch(vector_sql, vector_str)

            # --- SEARCH B: WEIGHTED FTS ON PRE-COMPUTED CLEAN SEARCH_VECTOR ---
            fts_sql = """
            SELECT wp_slug, title, seo_title, seo_description, featured_hash, created_at,
                   ts_rank_cd(search_vector, websearch_to_tsquery('english', $1)) AS rank_score
            FROM articles
            WHERE search_vector @@ websearch_to_tsquery('english', $1)
            ORDER BY rank_score DESC
            LIMIT 100;
            """
            fts_rows = await conn.fetch(fts_sql, query)

            # Multi-word queries me agar strict AND se kam results aayein toh relaxed OR fallback
            if len(fts_rows) < 5 and len(clean_words) > 1:
                or_terms = " | ".join(clean_words)
                fts_or_sql = """
                SELECT wp_slug, title, seo_title, seo_description, featured_hash, created_at,
                       ts_rank_cd(search_vector, to_tsquery('english', $1)) AS rank_score
                FROM articles
                WHERE search_vector @@ to_tsquery('english', $1)
                ORDER BY rank_score DESC
                LIMIT 100;
                """
                try:
                    or_rows = await conn.fetch(fts_or_sql, or_terms)
                    existing_fts = {r["wp_slug"] for r in fts_rows}
                    for r in or_rows:
                        if r["wp_slug"] not in existing_fts:
                            fts_rows.append(r)
                except Exception as or_err:
                    logger.warning(f"FTS OR fallback skipped: {or_err}")

            # --- SEARCH C: FUZZY / TYPO SEARCH USING word_similarity() ---
            if 1 <= len(clean_words) <= 5:
                try:
                    fuzzy_sql = """
                    SELECT wp_slug, title, seo_title, seo_description, featured_hash, created_at,
                           word_similarity($1, COALESCE(title, '') || ' ' || COALESCE(seo_title, '') || ' ' || COALESCE(seo_description, '')) AS sim_score
                    FROM articles
                    WHERE word_similarity($1, COALESCE(title, '') || ' ' || COALESCE(seo_title, '') || ' ' || COALESCE(seo_description, '')) > 0.35
                    ORDER BY sim_score DESC
                    LIMIT 50;
                    """
                    fuzzy_rows = await conn.fetch(fuzzy_sql, clean_query)
                except Exception as e:
                    logger.warning(f"Fuzzy search skipped (extension issue): {e}")

            # ============================================================
            # BALANCED RECIPROCAL RANK FUSION (RRF) + RELEVANCE FILTERING
            # ============================================================
            results_map = {}
            RRF_K = 25

            def ensure_entry(row):
                slug = row["wp_slug"]
                if slug in DUPLICATE_SLUGS:
                    return None
                if slug not in results_map:
                    results_map[slug] = {
                        "title": row["title"],
                        "seo_title": row.get("seo_title") or "",
                        "description": row["seo_description"] or "Read this amazing article to know more.",
                        "slug": slug,
                        "thumbnail_url": f"/img_asset/{row['featured_hash']}" if row["featured_hash"] else "",
                        "created_at": row.get("created_at"),
                        "score": 0.0,
                        "raw_sim": 0.0,
                        "fts_hit": False,
                        "fuzzy_sim": 0.0,
                        "exact_title_hit": False
                    }
                return results_map[slug]

            for idx, row in enumerate(vector_rows):
                entry = ensure_entry(row)
                if entry:
                    # Vector weight 5.5 + bonus for strong raw semantic similarity
                    entry["score"] += (5.5 / (RRF_K + idx + 1)) * (0.7 + float(row["raw_sim"]))
                    entry["raw_sim"] = max(entry["raw_sim"], float(row["raw_sim"]))

            for idx, row in enumerate(fts_rows):
                entry = ensure_entry(row)
                if entry:
                    entry["score"] += 3.5 / (RRF_K + idx + 1)
                    entry["fts_hit"] = True

            for idx, row in enumerate(fuzzy_rows):
                entry = ensure_entry(row)
                if entry:
                    entry["score"] += 1.0 / (RRF_K + idx + 1)
                    entry["fuzzy_sim"] = max(entry["fuzzy_sim"], float(row["sim_score"]))

            # --- WORD-BOUNDARY SAFE RANK PROTECTOR ---
            core_words = [w for w in clean_words if len(w) > 2]
            for slug, data in results_map.items():
                combined_title = f"{data['title']} {data['seo_title']}".lower()
                title_tokens = set(re.findall(r'\b\w+\b', combined_title))

                if clean_query and re.search(rf'\b{re.escape(clean_query)}\b', combined_title):
                    data["score"] *= 1.45
                    data["exact_title_hit"] = True
                elif core_words:
                    matched_count = sum(1 for w in core_words if w in title_tokens)
                    if matched_count == len(core_words):
                        data["score"] *= 1.25
                    elif matched_count >= max(1, len(core_words) / 2):
                        data["score"] *= 1.10

            # --- FILTER ONLY GENUINELY RELEVANT ARTICLES (NO FIXED TOP 10 CAP) ---
            relevant_items = [
                d for d in results_map.values()
                if d["fts_hit"] or d["exact_title_hit"] or d["raw_sim"] >= 0.52 or d["fuzzy_sim"] >= 0.45
            ]

            sorted_results = sorted(
                relevant_items,
                key=lambda x: (x["score"], x["created_at"] or datetime.min),
                reverse=True
            )

            # Relative score cutoff: agar top match bahut strong hai toh weak tail noise hata do
            if sorted_results:
                top_score = sorted_results[0]["score"]
                min_acceptable_score = top_score * 0.25
                sorted_results = [
                    r for r in sorted_results
                    if r["score"] >= min_acceptable_score or r["exact_title_hit"]
                ]

            final_results = [
                {
                    "title": r["title"],
                    "description": r["description"],
                    "slug": r["slug"],
                    "thumbnail_url": r["thumbnail_url"]
                } for r in sorted_results
            ]

            # Save to Search Result RAM Cache (10 min TTL)
            if len(SEARCH_RESULT_CACHE) >= MAX_SEARCH_RESULT_CACHE_ITEMS:
                SEARCH_RESULT_CACHE.clear()
            SEARCH_RESULT_CACHE[norm_query] = {
                "results": final_results,
                "expires": now + SEARCH_RESULT_CACHE_TTL
            }

            return {"status": "success", "total_results": len(final_results), "results": final_results}

    except Exception as e:
        logger.error(f"Hybrid search failed in DB: {e}")
        raise HTTPException(status_code=500, detail="Database search operation failed")
@app.post("/track")
async def track_user_visit(data: TrackData, request: Request, background_tasks: BackgroundTasks):
    """Receives non-blocking analytics data from frontend."""
    import urllib.parse
    import uuid
    
    # Get Real IP Address (Bypassing Cloudflare/Proxies)
    ip = request.headers.get("CF-Connecting-IP") or request.headers.get("X-Forwarded-For") or request.client.host
    if ip and "," in ip:
        ip = ip.split(",")[0].strip()
        
    # Schedule Geolocation fetch without blocking this response
    if ip and ip not in IP_GEO_CACHE:
        background_tasks.add_task(resolve_ip_geo, ip)
        
    # IST Time calculation (+5:30)
    ist_time = datetime.utcnow() + timedelta(hours=5, minutes=30)
    
    # Clean Referrer: Extract ONLY domain name (e.g., google.com)
    raw_ref = data.referrer if data.referrer else "Direct"
    clean_ref = "Direct"
    if raw_ref and raw_ref.lower() != "direct":
        if not raw_ref.startswith("http"):
            raw_ref = "http://" + raw_ref # Help urlparse detect domain correctly
        try:
            parsed = urllib.parse.urlparse(raw_ref)
            clean_ref = parsed.netloc if parsed.netloc else raw_ref
            if clean_ref.startswith("www."):
                clean_ref = clean_ref[4:] # Remove www.
        except:
            clean_ref = "Direct"
            
    if not clean_ref:
        clean_ref = "Direct"
    
    # Append to RAM Queue with Unique Log ID (Prevents Duplicates on Neon Timeout)
    ANALYTICS_QUEUE.append({
        "log_id": str(uuid.uuid4()),
        "slug": data.slug,
        "referrer": clean_ref,
        "user_id": data.user_id,
        "visit_count": 1, # Always fixed to 1 as per requirements
        "ip": ip,
        "timestamp": ist_time
    })
    
    return {"status": "ok"}
@app.get("/home")
async def redirect_old_home():
    # 301 Permanent Redirect for SEO juice transfer
    return RedirectResponse(url="/", status_code=301)
@app.get("/author.webp")
async def serve_author_img():
    """Serves the author profile image from the root directory with Cache-Control."""
    from fastapi.responses import FileResponse
    import os
    if os.path.exists("author.webp"):
        return FileResponse("author.webp", headers={"Cache-Control": "public, max-age=31536000, immutable"})
    return Response(status_code=404)

@app.get("/favicon.ico")
async def serve_favicon():
    """Serves the favicon from the root directory with Cache-Control."""
    from fastapi.responses import FileResponse
    import os
    if os.path.exists("favicon.ico"):
        return FileResponse("favicon.ico", headers={"Cache-Control": "public, max-age=31536000, immutable"})
    return Response(status_code=404)

# NEW: Route to serve preview.jpg for WhatsApp/Social Media
@app.get("/preview.jpg")
async def serve_preview_jpg():
    """Serves the default preview image for social media sharing."""
    from fastapi.responses import FileResponse
    import os
    if os.path.exists("preview.jpg"):
        return FileResponse("preview.jpg", headers={"Cache-Control": "public, max-age=31536000, immutable"})
    return Response(status_code=404)

@app.get("/sw.js")
@app.get("/sw.js")
async def serve_service_worker():
    """Serves the Service Worker file for PWA and offline caching."""
    from fastapi.responses import FileResponse
    import os
    # Check for both lowercase and uppercase filenames
    if os.path.exists("sw.js"):
        return FileResponse("sw.js", media_type="application/javascript")
    elif os.path.exists("sw.js"):
        return FileResponse("sw.js", media_type="application/javascript")
    return Response(status_code=404)

@app.get("/ads.txt")
@app.get("/Ads.txt")
async def serve_ads_txt():
    """Serves the ads.txt file for Google AdSense (Handles both Capital and Small URLs)"""
    from fastapi.responses import FileResponse
    import os
    
    # Pehle exact Capital 'A' wali file check karega jo tumne rakhi hai
    if os.path.exists("Ads.txt"):
        return FileResponse("Ads.txt", media_type="text/plain")
    # Agar future me kabhi small se replace ki toh usko bhi support karega
    elif os.path.exists("ads.txt"):
        return FileResponse("ads.txt", media_type="text/plain")
        
    return Response(status_code=404)
@app.get("/robots.txt")
async def robots_txt():
    """Tells search engines to crawl everything and where the sitemap is."""
    content = f"User-agent: *\nAllow: /\nSitemap: {APP_DOMAIN}/sitemap.xml"
    return Response(content=content, media_type="text/plain")

@app.get("/sitemap.xml")
async def sitemap_xml():
    """Generates an XML sitemap for Home, Static Pages, and Blogs."""
    import html
    
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    
    # 1. Add Home & Static Pages for SEO
    static_pages = ["", "/privacy-policy", "/terms-of-use", "/about-us", "/search", "/contact-us"]
    for page in static_pages:
        priority = "1.0" if page == "" else "0.8"
        xml += f'  <url>\n    <loc>{APP_DOMAIN}{page}</loc>\n    <priority>{priority}</priority>\n  </url>\n'
    
    # 2. Add all Blog URLs
    for short_slug, orig_url in URL_MAP_CACHE.items():
        wp_slug = orig_url.strip('/').split('/')[-1]
        safe_url = html.escape(f"{APP_DOMAIN}/{wp_slug}")
        xml += f'  <url>\n    <loc>{safe_url}</loc>\n    <priority>0.8</priority>\n  </url>\n'
        
    xml += '</urlset>'
    return Response(content=xml, media_type="application/xml")

HOMEPAGE_CACHE = {"html": None, "expires": 0}

@app.get("/")
async def serve_homepage():
    """O(1) Response Time. Returns pre-built Static HTML instantly."""
    return HTMLResponse(content=HOMEPAGE_CACHE["html"])



@app.get("/more", response_class=HTMLResponse)
async def load_more(offset: int = 20):
    async with db_pool.acquire() as conn:
        posts = await conn.fetch("SELECT wp_slug, title, created_at, featured_hash FROM articles ORDER BY created_at DESC NULLS LAST LIMIT 12 OFFSET $1", offset)

    html_snippets = ""
    for post in posts:
        date_str = post['created_at'].strftime('%m/%d/%Y') if post.get('created_at') else ''
        main_img = f"/img_asset/{post['featured_hash']}" if post.get('featured_hash') else '/author.webp'
        clean_title = post['title'].replace('"', '&quot;')
        
        html_snippets += f'''
        <a href="/{post['wp_slug']}" class="glass-list-item rounded-2xl p-4 flex gap-4 cursor-pointer group animate-fade-in block text-inherit no-underline">
            <div class="w-24 h-24 md:w-32 md:h-32 flex-shrink-0 rounded-xl overflow-hidden relative shadow-sm">
                <img src="{main_img}" loading="lazy" class="w-full h-full object-cover group-hover:scale-110 transition duration-500" alt="{clean_title}">
            </div>
            <div class="flex flex-col justify-center flex-1 min-w-0">
                <h3 class="font-bold text-green-900 leading-snug mb-2 text-sm md:text-base line-clamp-2 group-hover:text-green-700 transition-colors">{post['title']}</h3>
                <div class="flex items-center gap-2 text-xs text-green-700/80 mb-2">
                    <i class="far fa-calendar"></i><span>{date_str}</span>
                </div>
                <span class="text-xs text-green-600 font-medium group-hover:underline flex items-center gap-1">
                    Read Article <i class="fas fa-arrow-right text-[10px]"></i>
                </span>
            </div>
        </a>
        '''
    return html_snippets
def get_image_mime_type(img_bytes: bytes) -> str:
    """Reads file signatures to return correct MIME type, avoiding broken images."""
    if img_bytes.strip().startswith(b'<svg') or img_bytes.strip().startswith(b'<?xml'): return "image/svg+xml"
    if img_bytes.startswith(b'\x89PNG'): return "image/png"
    if img_bytes.startswith(b'GIF8'): return "image/gif"
    if img_bytes.startswith(b'\xff\xd8'): return "image/jpeg"
    return "image/webp"

@app.get("/img_asset/{img_hash}")
async def serve_optimized_image(img_hash: str):
    """Serves optimized images intelligently based on their real format."""
    cache_headers = {"Cache-Control": "public, max-age=31536000, immutable"}
    
    # Check RAM
    if img_hash in IMAGE_CACHE:
        update_cache_metrics(IMAGE_CACHE[img_hash])
        img_bytes = IMAGE_CACHE[img_hash]["bytes"]
        mime = get_image_mime_type(img_bytes)
        return Response(content=img_bytes, media_type=mime, headers=cache_headers)
        
    # Check DB
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow("SELECT image_data FROM images WHERE image_hash = $1", img_hash)
        if row:
            img_bytes = row['image_data']
            add_image_to_cache(img_hash, img_bytes)
            mime = get_image_mime_type(img_bytes)
            return Response(content=img_bytes, media_type=mime, headers=cache_headers)
            
    return Response(status_code=404)
@app.get("/{slug}.png")
async def legacy_og_image(slug: str):
    """Fallback route for older platforms requesting .png specifically. Serves webp internally."""
    wp_slug = slug
    
    # Check if a short slug was passed instead of wp_slug
    if slug in URL_MAP_CACHE:
        wp_slug = URL_MAP_CACHE[slug].strip('/').split('/')[-1]
        
    article = ARTICLE_CACHE.get(wp_slug)
    
    if article and article.get('featured_hash'):
        return RedirectResponse(url=f"/img_asset/{article['featured_hash']}")
    return Response(status_code=404)

from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import json

# Tumhari hardcoded key (Dhyan rakhna, frontend me leak nahi hogi kyunki call backend se hai)

class ChatRequest(BaseModel):
    slug: str
    query: str
    history: list # [{"role": "user", "content": "hi"}, {"role": "ai", "content": "hello"}]

@app.post("/ai-chat")
async def handle_ai_chat(req: ChatRequest, request: Request):
    """Handles AI queries with streaming and DB caching for fixed prompts."""
    # Origin check (Security)
    origin = request.headers.get("origin", "")
    if origin and "pranavblog.online" not in origin and "localhost" not in origin and "127.0.0.1" not in origin:
        raise HTTPException(status_code=403, detail="Forbidden")

    # Fetch Blog Context
    article = ARTICLE_CACHE.get(req.slug)
    if not article:
        raise HTTPException(status_code=404, detail="Blog context not found")
    
    soup = BeautifulSoup(article["content_html"], 'html.parser')
    clean_text = soup.get_text(separator=" ", strip=True)

    is_summary_req = req.query.lower().strip() == "summarize this article"
    is_facts_req = req.query.lower().strip() == "explain all important facts of this article"

    # 1. CHECK CACHE IN DB (For the two fixed buttons)
    if is_summary_req or is_facts_req:
        col_name = "ai_summary" if is_summary_req else "ai_facts"
        async with db_pool.acquire() as conn:
            row = await conn.fetchrow(f"SELECT {col_name} FROM articles WHERE wp_slug = $1", req.slug)
            if row and row[col_name]:
                # Custom generator to act like a stream for frontend consistency
                async def cached_stream():
                    yield f"data: {json.dumps({'chunk': row[col_name]})}\n\n"
                return StreamingResponse(cached_stream(), media_type="text/event-stream")

    # 2. CALL GEMINI API (Stream Mode)
    # 2. CALL GEMINI API (Stream Mode with Random Fallback)
    system_prompt = f"""You are an engaging, helpful AI assistant on Pranav's Blog. 
Your task is to answer the user's questions strictly based on the following article.
Be attractive in your formatting (use bullet points, bold text). Do NOT write very long responses. Keep it concise, energetic, short, and to the point.
If they ask something unrelated to the article, politely bring them back to the topic.

Article Title: {article['title']}
Article Content: {clean_text[:150000]} # Limit to save tokens
"""

    gemini_history = []
    for msg in req.history:
        role = "user" if msg["role"] == "user" else "model"
        gemini_history.append({"role": role, "parts": [{"text": msg["content"]}]})
    
    gemini_history.append({"role": "user", "parts": [{"text": req.query}]})

    payload = {
        "systemInstruction": {"role": "system", "parts": [{"text": system_prompt}]},
        "contents": gemini_history,
        "generationConfig": {"temperature": 1.0}
    }

    async def event_generator():
        # 1. Sabhi keys ko randomly shuffle karo
        available_keys = GEMINI_KEYS.copy()
        random.shuffle(available_keys)
        
        full_response = ""
        success = False
        
        # 2. Ek-ek karke try karo
        for api_key in available_keys:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:streamGenerateContent?alt=sse&key={api_key}"
            
            try:
                async with httpx.AsyncClient() as client:
                    async with client.stream("POST", url, json=payload, timeout=30.0) as response:
                        # Agar key block ho gayi ya quota full hai toh 200 nahi aayega
                        if response.status_code != 200:
                            logger.warning(f"AI Chat failed with status {response.status_code}. Trying next random key...")
                            continue # Try next key in the loop
                            
                        # Agar status 200 hai, matlab key chal gayi
                        success = True
                        async for line in response.aiter_lines():
                            if line.startswith("data: "):
                                data_str = line[6:]
                                if data_str == "[DONE]":
                                    break
                                try:
                                    chunk_data = json.loads(data_str)
                                    text_chunk = chunk_data["candidates"][0]["content"]["parts"][0]["text"]
                                    full_response += text_chunk
                                    yield f"data: {json.dumps({'chunk': text_chunk})}\n\n"
                                except Exception:
                                    continue
                                    
                # Agar ek key perfectly stream ho gayi, toh bahar nikal aao
                if success:
                    break 

            except Exception as e:
                logger.error(f"AI Chat Error with current key: {e}. Trying next...")
                continue # Network error pe bhi next key try karega

        # 3. Agar saari keys try karne ke baad bhi fail hua
        if not success:
             yield f"data: {json.dumps({'chunk': 'Sorry, all my AI resources are currently busy. Please try again in a few minutes!'})}\n\n"
             return

        # Save to DB if it was a fixed prompt and succeeded
        if full_response and (is_summary_req or is_facts_req):
            col_name = "ai_summary" if is_summary_req else "ai_facts"
            async with db_pool.acquire() as conn:
                await conn.execute(f"UPDATE articles SET {col_name} = $1 WHERE wp_slug = $2", full_response, req.slug)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
@app.get("/ai-chat.js")
async def serve_ai_chat_js():
    """Serves the frontend JS for the AI widget."""
    from fastapi.responses import FileResponse
    import os
    if os.path.exists("ai-chat.js"):
        return FileResponse("ai-chat.js", media_type="application/javascript")
    return Response(status_code=404)


# ==========================================
# --- LIVE BROADCAST DASHBOARD ROUTES ---
# ==========================================

@app.get("/broadcast", response_class=HTMLResponse)
async def serve_broadcast_dashboard():
    """Ek self-contained modern HTML page jo live broadcast handle karega."""
    html_content = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Broadcast Dashboard - Pranav's Blog</title>
        <script src="https://cdn.tailwindcss.com"></script>
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
        <style>
            body { background: #0f172a; color: white; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }
            .glass { background: rgba(30, 41, 59, 0.7); backdrop-filter: blur(10px); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 1rem; }
            #terminal { background: #000; font-family: monospace; height: 300px; overflow-y: auto; padding: 1rem; border-radius: 0.5rem; color: #10b981; }
            #terminal p { margin: 0.2rem 0; font-size: 0.85rem; }
            .text-error { color: #ef4444; }
            .text-warn { color: #f59e0b; }
            .text-success { color: #10b981; }
            .text-info { color: #3b82f6; }
        </style>
    </head>
    <body class="min-h-screen flex items-center justify-center p-4">

        <!-- Login Screen -->
        <div id="loginScreen" class="glass p-8 w-full max-w-md text-center">
            <i class="fas fa-satellite-dish text-5xl text-blue-500 mb-4"></i>
            <h2 class="text-2xl font-bold mb-6">Broadcast Login</h2>
            <input type="text" id="username" placeholder="Username" class="w-full mb-4 p-3 rounded bg-gray-800 border border-gray-700 focus:border-blue-500 outline-none">
            <input type="password" id="password" placeholder="Password" class="w-full mb-6 p-3 rounded bg-gray-800 border border-gray-700 focus:border-blue-500 outline-none">
            <button onclick="login()" class="w-full bg-blue-600 hover:bg-blue-700 py-3 rounded font-bold transition">Access Dashboard</button>
            <p id="loginError" class="text-red-400 mt-4 text-sm hidden">Invalid Credentials</p>
        </div>

        <!-- Main Dashboard (Hidden initially) -->
        <div id="dashboardScreen" class="glass p-8 w-full max-w-4xl hidden">
            <div class="flex justify-between items-center mb-8 border-b border-gray-700 pb-4">
                <h1 class="text-2xl font-bold flex items-center gap-3"><i class="fas fa-satellite-dish text-blue-500"></i> Push Broadcast Center</h1>
                <div class="text-right">
                    <p class="text-sm text-gray-400">Total Subscribers</p>
                    <p id="subsCount" class="text-3xl font-bold text-green-400">0</p>
                </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-3 gap-6 mb-6">
                <div class="md:col-span-2">
                    <label class="block text-sm text-gray-400 mb-2">Select Article to Broadcast</label>
                    <select id="postSelector" class="w-full p-3 rounded bg-gray-800 border border-gray-700 focus:border-blue-500 outline-none text-white">
                        <option value="">Loading posts...</option>
                    </select>
                </div>
                <div class="flex items-end">
                    <button id="sendBtn" onclick="startBroadcast()" class="w-full bg-green-600 hover:bg-green-700 py-3 rounded font-bold transition shadow-lg flex justify-center items-center gap-2">
                        <i class="fas fa-paper-plane"></i> Send Broadcast Now
                    </button>
                </div>
            </div>

            <!-- Progress Bar -->
            <div class="mb-4">
                <div class="flex justify-between text-sm mb-1 text-gray-400">
                    <span id="progressText">Waiting to start...</span>
                    <span id="progressPercent">0%</span>
                </div>
                <div class="w-full bg-gray-800 rounded-full h-4">
                    <div id="progressBar" class="bg-blue-500 h-4 rounded-full transition-all duration-300" style="width: 0%"></div>
                </div>
            </div>

            <!-- Live Terminal -->
            <div id="terminal" class="shadow-inner shadow-black">
                <p class="text-gray-500">>> System ready. Awaiting command...</p>
            </div>
        </div>

        <script>
            let creds = {};

            async function login() {
                const u = document.getElementById('username').value;
                const p = document.getElementById('password').value;
                document.getElementById('loginError').classList.add('hidden');
                
                try {
                    const res = await fetch('/admin/broadcast/data', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ username: u, password: p })
                    });
                    
                    if(res.ok) {
                        const data = await res.json();
                        creds = { username: u, password: p };
                        
                        document.getElementById('loginScreen').classList.add('hidden');
                        document.getElementById('dashboardScreen').classList.remove('hidden');
                        
                        document.getElementById('subsCount').innerText = data.subs_count;
                        const sel = document.getElementById('postSelector');
                        sel.innerHTML = '<option value="">-- Choose a post --</option>';
                        data.blogs.forEach(b => {
                            sel.innerHTML += `<option value="${b.wp_slug}">${b.title}</option>`;
                        });
                    } else {
                        document.getElementById('loginError').classList.remove('hidden');
                    }
                } catch(e) { alert("Network Error"); }
            }

            function logTerminal(msg, type='info') {
                const term = document.getElementById('terminal');
                const p = document.createElement('p');
                p.className = `text-${type}`;
                const time = new Date().toLocaleTimeString();
                p.innerText = `[${time}] ${msg}`;
                term.appendChild(p);
                term.scrollTop = term.scrollHeight; // Auto scroll
            }

            async function startBroadcast() {
                const slug = document.getElementById('postSelector').value;
                if(!slug) return alert("Please select a post first!");
                
                if(!confirm("Are you sure you want to broadcast this post to ALL subscribers?")) return;

                const btn = document.getElementById('sendBtn');
                btn.disabled = true;
                btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Broadcasting...';
                document.getElementById('terminal').innerHTML = ''; // clear terminal
                logTerminal("Initializing Broadcast Stream...", "info");

                try {
                    const response = await fetch('/admin/broadcast/send', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ ...creds, wp_slug: slug })
                    });

                    if(!response.ok) throw new Error("Failed to start stream");

                    const reader = response.body.getReader();
                    const decoder = new TextDecoder("utf-8");
                    let buffer = "";

                    while (true) {
                        const { value, done } = await reader.read();
                        if (done) break;
                        buffer += decoder.decode(value, { stream: true });
                        
                        let boundary = buffer.indexOf('\\n\\n');
                        while(boundary !== -1) {
                            let chunkStr = buffer.slice(0, boundary).trim();
                            buffer = buffer.slice(boundary + 2);
                            
                            if (chunkStr.startsWith('data: ')) {
                                try {
                                    let data = JSON.parse(chunkStr.slice(6));
                                    
                                    if(data.type === 'start') {
                                        logTerminal(`Targeting ${data.total} endpoints. Dispatching payloads...`, "info");
                                    } 
                                    else if (data.type === 'progress') {
                                        const pct = Math.round((data.current / data.total) * 100);
                                        document.getElementById('progressBar').style.width = `${pct}%`;
                                        document.getElementById('progressPercent').innerText = `${pct}%`;
                                        document.getElementById('progressText').innerText = `Sending: ${data.current} / ${data.total}`;
                                        
                                        if(data.status === 'sent') logTerminal(`[Endpoint ${data.current}] -> Delivered Successfully`, "success");
                                        else if(data.status === 'unsub') logTerminal(`[Endpoint ${data.current}] -> Unsubscribed. Removed from DB.`, "warn");
                                        else logTerminal(`[Endpoint ${data.current}] -> Failed: ${data.msg}`, "error");
                                    }
                                    else if (data.type === 'done') {
                                        logTerminal(`=================================`, "info");
                                        logTerminal(`BROADCAST COMPLETE!`, "success");
                                        logTerminal(`Successfully Delivered: ${data.success}`, "success");
                                        logTerminal(`Failed / Removed: ${data.failed}`, "error");
                                        btn.disabled = false;
                                        btn.innerHTML = '<i class="fas fa-paper-plane"></i> Send Broadcast Now';
                                    }
                                    else if (data.type === 'fatal') {
                                        logTerminal(`CRITICAL ERROR: ${data.msg}`, "error");
                                        btn.disabled = false;
                                    }
                                } catch(e) { console.error("Parse error", chunkStr); }
                            }
                            boundary = buffer.indexOf('\\n\\n');
                        }
                    }
                } catch(e) {
                    logTerminal(`Connection Error: ${e.message}`, "error");
                    btn.disabled = false;
                    btn.innerHTML = '<i class="fas fa-paper-plane"></i> Send Broadcast Now';
                }
            }
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)

@app.post("/admin/broadcast/data")
async def get_broadcast_data(req: BroadcastDataReq):
    """Broadcast UI load hone par total count aur blogs ki list bhejta hai."""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    async with db_pool.acquire() as conn:
        subs_count = await conn.fetchval("SELECT COUNT(*) FROM push_subscriptions")
        
    blogs = [{"wp_slug": k, "title": v.get("title", "")} for k, v in ARTICLE_CACHE.items()]
    blogs.sort(key=lambda x: x["title"])
    
    return {"status": "success", "subs_count": subs_count, "blogs": blogs}

@app.post("/admin/broadcast/send")
async def send_live_broadcast(req: BroadcastSendReq):
    """Server-Sent Events (SSE) stream karta hai taaki frontend par live logs dikhe."""
    if req.username != ADMIN_USER or req.password != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    article = ARTICLE_CACHE.get(req.wp_slug)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
        
    async def broadcast_stream():
        try:
            async with db_pool.acquire() as conn:
                subs = await conn.fetch("SELECT endpoint, p256dh, auth FROM push_subscriptions")
                
            total = len(subs)
            yield f"data: {json.dumps({'type': 'start', 'total': total})}\n\n"
            
            if total == 0:
                yield f"data: {json.dumps({'type': 'done', 'success': 0, 'failed': 0})}\n\n"
                return
                
            seo_title = article.get("seo_title") or article["title"]
            seo_desc = article.get("seo_description") or "Check out our latest article!"
            
            # Agar old post me image na ho toh preview image lagao
            icon_url = f"/img_asset/{article['featured_hash']}" if article.get('featured_hash') else "/preview.jpg"
            
            payload = json.dumps({
                "title": seo_title,
                "body": seo_desc[:120] + "...",
                "url": f"/{req.wp_slug}",
                "icon": icon_url
            })
            
            success_count = 0
            failed_count = 0
            
            async with db_pool.acquire() as conn:
                for i, sub in enumerate(subs):
                    try:
                        sub_info = {"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}}
                        
                        await asyncio.to_thread(
                            webpush,
                            subscription_info=sub_info,
                            data=payload,
                            vapid_private_key=VAPID_PRIVATE_KEY,
                            vapid_claims=VAPID_CLAIMS
                        )
                        success_count += 1
                        yield f"data: {json.dumps({'type': 'progress', 'current': i+1, 'total': total, 'status': 'sent'})}\n\n"
                        
                    except WebPushException as ex:
                        failed_count += 1
                        # Agar user ne notification band kar diya hai, toh DB se delete kar do
                        if ex.response and ex.response.status_code in [404, 410]:
                            await conn.execute("DELETE FROM push_subscriptions WHERE endpoint = $1", sub["endpoint"])
                            yield f"data: {json.dumps({'type': 'progress', 'current': i+1, 'total': total, 'status': 'unsub'})}\n\n"
                        else:
                            yield f"data: {json.dumps({'type': 'progress', 'current': i+1, 'total': total, 'status': 'error', 'msg': str(ex.response.status_code) if ex.response else 'Unknown'})}\n\n"
                    except Exception as e:
                        failed_count += 1
                        yield f"data: {json.dumps({'type': 'progress', 'current': i+1, 'total': total, 'status': 'error', 'msg': str(e)})}\n\n"
                        
                    # Ek chota sa delay taaki server/CPU par achanak se extreme load na pade
                    await asyncio.sleep(0.05)
                    
            yield f"data: {json.dumps({'type': 'done', 'success': success_count, 'failed': failed_count})}\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'type': 'fatal', 'msg': str(e)})}\n\n"

    return StreamingResponse(broadcast_stream(), media_type="text/event-stream")
    

# ==========================================
# --- RAZORPAY PAYMENT & WEBHOOK ROUTES ---
# ==========================================

class CreateOrderRequest(BaseModel):
    amount: float
    plan_name: str

class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str

@app.get("/payment", response_class=HTMLResponse)
async def serve_payment_page():
    """Serves the Razorpay payment.html page."""
    import os
    if os.path.exists("payment.html"):
        return FileResponse("payment.html")
    return HTMLResponse("<h1>payment.html not found! Server pe payment.html upload karein.</h1>", status_code=404)

@app.post("/api/payment/create-order")
async def create_razorpay_order(req: CreateOrderRequest):
    """Creates a Razorpay Order & Payment Link dynamically for the selected plan or custom amount."""
    if req.amount < 1:
        raise HTTPException(status_code=400, detail="Amount kam se kam ₹1 hona chahiye.")

    amount_in_paise = int(round(req.amount * 100))
    receipt_id = f"rcpt_{uuid.uuid4().hex[:10]}"

    order_payload = {
        "amount": amount_in_paise,
        "currency": "INR",
        "receipt": receipt_id,
        "notes": {
            "plan_name": req.plan_name
        }
    }

    try:
        async with httpx.AsyncClient() as client:
            # 1. Create Order for Standard Checkout Popup
            resp = await client.post(
                "https://api.razorpay.com/v1/orders",
                json=order_payload,
                auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET),
                timeout=15.0
            )
            if resp.status_code != 200:
                logger.error(f"Razorpay Order Error: {resp.text}")
                raise HTTPException(status_code=500, detail="Razorpay order create nahi ho paya.")

            order_data = resp.json()
            order_id = order_data["id"]

            # 2. Optional: Generate Shareable Payment Link as well
            plink_payload = {
                "amount": amount_in_paise,
                "currency": "INR",
                "description": f"To The Point - {req.plan_name}",
                "notes": {"order_id": order_id, "plan_name": req.plan_name}
            }
            plink_resp = await client.post(
                "https://api.razorpay.com/v1/payment_links",
                json=plink_payload,
                auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET),
                timeout=10.0
            )
            short_url = plink_resp.json().get("short_url") if plink_resp.status_code == 200 else None

        # DB me entry save karein
        async with db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO payments (order_id, plan_name, amount, status)
                VALUES ($1, $2, $3, 'created')
            """, order_id, req.plan_name, amount_in_paise)

        return {
            "status": "success",
            "key_id": RAZORPAY_KEY_ID,
            "order_id": order_id,
            "amount": amount_in_paise,
            "currency": "INR",
            "plan_name": req.plan_name,
            "payment_link": short_url
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Create Order Exception: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/payment/verify")
async def verify_razorpay_payment(req: VerifyPaymentRequest):
    """Frontend checkout ke baad signature verify karke payment successful mark karta hai."""
    try:
        msg = f"{req.razorpay_order_id}|{req.razorpay_payment_id}"
        generated_signature = hmac.new(
            RAZORPAY_KEY_SECRET.encode("utf-8"),
            msg.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(generated_signature, req.razorpay_signature):
            raise HTTPException(status_code=400, detail="Payment Signature Verification Failed!")

        async with db_pool.acquire() as conn:
            await conn.execute("""
                UPDATE payments
                SET payment_id = $1, signature = $2, status = 'successful', updated_at = CURRENT_TIMESTAMP
                WHERE order_id = $3
            """, req.razorpay_payment_id, req.razorpay_signature, req.razorpay_order_id)

        logger.info(f"✅ Payment Verified Successfully! Order: {req.razorpay_order_id} | Payment: {req.razorpay_payment_id}")
        return {
            "status": "success",
            "message": "Payment Verified & Successful!",
            "payment_id": req.razorpay_payment_id,
            "order_id": req.razorpay_order_id
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Payment Verification Error: {e}")
        raise HTTPException(status_code=500, detail="Verification failed on server.")

@app.post("/api/payment/webhook")
async def razorpay_webhook(request: Request):
    """Razorpay Server-to-Server Webhook handler."""
    raw_body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature", "")

    try:
        # Agar webhook secret match kare ya direct key secret se sign ho, dono verify kar sake
        valid_sig = False
        for secret_to_check in [RAZORPAY_WEBHOOK_SECRET, RAZORPAY_KEY_SECRET]:
            if secret_to_check:
                expected = hmac.new(secret_to_check.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
                if hmac.compare_digest(expected, signature):
                    valid_sig = True
                    break

        payload = json.loads(raw_body.decode("utf-8"))
        event = payload.get("event", "")
        logger.info(f"🔔 Razorpay Webhook Received: {event} (Signature Valid: {valid_sig})")

        if event in ["payment.captured", "order.paid", "payment_link.paid"]:
            payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
            order_id = payment_entity.get("order_id") or payload.get("payload", {}).get("payment_link", {}).get("entity", {}).get("notes", {}).get("order_id")
            payment_id = payment_entity.get("id")

            if order_id:
                async with db_pool.acquire() as conn:
                    await conn.execute("""
                        UPDATE payments
                        SET payment_id = COALESCE($1, payment_id), status = 'webhook_verified', updated_at = CURRENT_TIMESTAMP
                        WHERE order_id = $2
                    """, payment_id, order_id)
                logger.info(f"✅ Webhook updated DB for Order: {order_id}")

        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Webhook processing error: {e}")
        return {"status": "error", "detail": str(e)}

@app.get("/api/payment/status/{order_id}")
async def check_payment_status(order_id: str):
    """Order ka live status DB se check karne ke liye (Webhook ya Payment Link ke liye useful)."""
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow("SELECT order_id, payment_id, plan_name, amount, status FROM payments WHERE order_id = $1", order_id)
        if not row:
            raise HTTPException(status_code=404, detail="Order not found")
        return dict(row)


@app.get("/{slug}")
async def server_side_rendered_blog(slug: str):    
    """
    O(1) Time Complexity Route (Ultra Fast).
    Ab ye Disk se index.html read nahi karta aur 50 replacements nahi karta.
    RAM me rakha hua BASE_BLOG_HTML uthata hai aur placeholders inject karke de deta hai.
    """
    import os
    from fastapi.responses import FileResponse
    
    # 1. STATIC PAGES BYPASS
    allowed_folders = ["about-us", "terms-of-use", "privacy-policy", "login", "admin", "generate", "signup", "comtact-us"]
    if slug in allowed_folders:
        base_dir = os.getcwd()
        folder_index = os.path.join(base_dir, slug, "index.html")
        fallback_html = os.path.join(base_dir, f"{slug}.html")
        if os.path.isfile(folder_index): return FileResponse(folder_index)
        if os.path.isfile(fallback_html): return FileResponse(fallback_html)

    # 2. NORMAL BLOG ROUTING
    wp_slug = slug
    original_url = None
    if slug in URL_MAP_CACHE:
        original_url = URL_MAP_CACHE[slug]
        wp_slug = original_url.strip('/').split('/')[-1]
    else:
        for short, orig in URL_MAP_CACHE.items():
            if orig.strip('/').split('/')[-1] == wp_slug:
                original_url = orig
                break

    if wp_slug not in ARTICLE_CACHE and not original_url:
        return RedirectResponse(url=HOME_PAGE_URL)

    article = ARTICLE_CACHE.get(wp_slug)
    if not article:
        async with httpx.AsyncClient() as client:
            success = await scrape_and_save_article(wp_slug, client)
            if success:
                article = ARTICLE_CACHE.get(wp_slug)
    
    if not article:
        return HTMLResponse("<h1>Error Processing Article. Please try again later.</h1>", status_code=500)

    update_cache_metrics(article)

    # 3. PREPARE 4 RECOMMENDATIONS
    all_short_slugs = list(URL_MAP_CACHE.keys())
    current_short_slug = None
    for short, orig in URL_MAP_CACHE.items():
        if orig.strip('/').split('/')[-1] == wp_slug:
            current_short_slug = short
            break
            
    valid_short_slugs = [s for s in all_short_slugs if s != current_short_slug and URL_MAP_CACHE[s].strip('/').split('/')[-1] not in DUPLICATE_SLUGS]
    final_recs_wp_slugs = []
    
    top_related_wp_slugs = RECOMMENDATION_MAP.get(wp_slug, [])
    for rel_slug in top_related_wp_slugs:
        if rel_slug in ARTICLE_CACHE and rel_slug not in DUPLICATE_SLUGS:
            final_recs_wp_slugs.append(rel_slug)

    random.shuffle(valid_short_slugs)
    for r_short in valid_short_slugs:
        if len(final_recs_wp_slugs) >= 4: break
        r_wp_slug = URL_MAP_CACHE[r_short].strip('/').split('/')[-1]
        if r_wp_slug not in final_recs_wp_slugs and r_wp_slug != wp_slug:
            final_recs_wp_slugs.append(r_wp_slug)
    
    rec_html_block = ""
    for r_wp_slug in final_recs_wp_slugs:
        rec_article = ARTICLE_CACHE.get(r_wp_slug)
        if rec_article:
            r_title = rec_article['title']            
            r_hash = rec_article.get('featured_hash')
            clean_r_title = r_title.replace('"', "'") 
            img_html = f'<div class="h-40 w-full overflow-hidden bg-gray-100"><img src="/img_asset/{r_hash}" alt="Read more about: {clean_r_title}" class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500" loading="lazy"></div>' if r_hash else '<div class="h-40 w-full bg-green-50 flex items-center justify-center"><i class="fas fa-leaf text-green-200 text-4xl"></i></div>'            
            rec_html_block += f"""
                <a href="/{r_wp_slug}" class="glass-morphism glass-card rounded-xl overflow-hidden group block text-left">
                    {img_html}
                    <div class="p-5">
                        <h3 class="font-bold text-green-900 leading-tight mb-2 group-hover:text-green-700 transition-colors line-clamp-2">{r_title}</h3>
                        <div class="text-xs text-gray-500 font-semibold uppercase tracking-wide mt-2">Read Article <i class="fas fa-arrow-right ml-1"></i></div>
                    </div>
                </a>
            """

    # 4. FETCH PRE-COMPILED BASE HTML (From RAM)
    if not BASE_BLOG_HTML:
        return HTMLResponse("<h1>Server is still booting up. Refresh in a second!</h1>", status_code=503)
        
    html = BASE_BLOG_HTML

    # 5. PREPARE DYNAMIC SEO DATA
    # 5. PREPARE DYNAMIC SEO DATA
    # NEW: Added fallback to preview.jpg if featured_hash is missing
    og_image_link = f"{APP_DOMAIN}/img_asset/{article['featured_hash']}" if article.get('featured_hash') else f"{APP_DOMAIN}/preview.jpg"
    raw_title = article["title"].replace('"', "'")    
    seo_title = article.get("seo_title") or raw_title
    seo_title = seo_title.replace('"', "'")
    
    seo_desc = article.get("seo_description")
    needs_title = not article.get("seo_title")
    needs_desc = not seo_desc

    if not seo_desc:
        temp_soup = BeautifulSoup(article["content_html"], 'html.parser')
        plain_text = temp_soup.get_text(separator=" ", strip=True).replace('"', "'")
        seo_desc = plain_text[:155] + "..." if len(plain_text) > 155 else plain_text
    else:
        seo_desc = seo_desc.replace('"', "'")
        
    if needs_title or needs_desc:
        asyncio.create_task(background_update_seo_data(wp_slug, article["content_html"], needs_title, needs_desc))

    # 6. AUTO-UPDATE ALT TAGS & HEADINGS (For Old Posts DB)
    content_soup = BeautifulSoup(article["content_html"], 'html.parser')
    img_counter = 1
    needs_db_update = False
    
    for img in content_soup.find_all('img'):
        if not img.get('alt'):
            img['alt'] = f"{raw_title} - Graphic Illustration {img_counter}"
            needs_db_update = True
        img_counter += 1
        
    for tag in content_soup.find_all(['h4', 'h5', 'h6']):
        tag.name = 'p'
        tag['class'] = tag.get('class', []) + ['text-xl', 'font-semibold', 'mt-6', 'mb-3', 'text-green-800', 'block']
        needs_db_update = True        

    final_content_html = str(content_soup)    
    
    if needs_db_update:
        ARTICLE_CACHE[wp_slug]["content_html"] = final_content_html 
        try:
            asyncio.create_task(db_pool.execute("UPDATE articles SET content_html = $1 WHERE wp_slug = $2", final_content_html, wp_slug))
        except Exception as e:
            logger.error(f"Failed to update old post tags for {wp_slug}: {e}")

    # 7. INJECT DYNAMIC DATA INTO PLACEHOLDERS (SUPER FAST)
    # 7. INJECT DYNAMIC DATA INTO PLACEHOLDERS (SUPER FAST)
    html = html.replace('{{SEO_TITLE}}', seo_title)
    html = html.replace('{{SEO_DESC}}', seo_desc)
    html = html.replace('{{OG_IMAGE}}', og_image_link)
    html = html.replace('{{BLOG_TITLE}}', article["title"])
    html = html.replace('{{BLOG_CONTENT}}', final_content_html)
    
    # NEW: POST_URL replace taaki LinkedIn ko sahi link mile
    html = html.replace('{{POST_URL}}', f"{APP_DOMAIN}/{slug}")    
    # Featured Image Injection
    if article.get('featured_hash'):
        html = html.replace('{{FI_CLASS}}', 'w-full rounded-2xl overflow-hidden shadow-lg mb-6')
        html = html.replace('{{FI_SRC}}', f"/img_asset/{article['featured_hash']}")
        html = html.replace('{{FI_ALT}}', f"{raw_title} - Featured Cover Image")
    else:
        # Hide the featured image block if none exists
        html = html.replace('{{FI_CLASS}}', 'w-full h-64 md:h-80 rounded-2xl overflow-hidden shadow-lg hidden mb-6')
        html = html.replace('{{FI_SRC}}', "")
        html = html.replace('{{FI_ALT}}', "Blog Featured Image")

    # Author Card Injection
    if rec_html_block:
        author_card_html = """
        <style>.author-card-wrapper { background: rgba(255, 255, 255, 0.75); backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px); border: 1px solid rgba(255, 255, 255, 0.6); border-radius: 1.5rem; padding: 1.5rem 2rem; margin-top: 2.5rem; margin-bottom: 2.5rem; display: flex; align-items: center; gap: 1.5rem; box-shadow: 0 8px 32px 0 rgba(31, 38, 135, 0.1); font-family: 'Quicksand', sans-serif; position: relative; } .author-img-box { width: 110px; height: 110px; border-radius: 50%; padding: 4px; background: linear-gradient(135deg, #10b981 0%, #047857 100%); flex-shrink: 0; box-shadow: 0 8px 25px rgba(16, 185, 129, 0.3); } .author-img-box img { width: 100%; height: 100%; object-fit: cover; border-radius: 50%; border: 3px solid #ffffff; background-color: #ffffff; pointer-events: none; -webkit-user-drag: none; } .author-info { flex-grow: 1; } .author-label { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; color: #059669; font-weight: 700; display: block; margin-bottom: 0.3rem; } .author-name { font-size: 1.5rem; color: #064e3b; font-weight: 700; margin: 0 0 0.2rem 0; display: flex; align-items: center; gap: 0.4rem; } .author-title { color: #047857; font-weight: 600; font-size: 0.95rem; margin: 0 0 0.4rem 0; } .author-loc { color: #6b7280; font-size: 0.85rem; font-weight: 600; margin: 0 0 1rem 0; display: flex; align-items: center; gap: 0.4rem; } .author-actions { display: flex; gap: 0.8rem; flex-wrap: wrap; } .author-btn { display: inline-flex; align-items: center; justify-content: center; gap: 0.4rem; padding: 0.5rem 1.2rem; border-radius: 50px; font-weight: 700; font-size: 0.85rem; text-decoration: none; transition: all 0.3s ease; flex: 1; text-align: center; color: #ffffff !important; } .author-btn-in { background: #0284c7; border: 1px solid #0369a1; } .author-btn-in:hover { background: #0369a1; transform: translateY(-2px); box-shadow: 0 4px 12px rgba(2, 132, 199, 0.3); } .author-btn-mail { background: #dc2626; border: 1px solid #b91c1c; } .author-btn-mail:hover { background: #b91c1c; transform: translateY(-2px); box-shadow: 0 4px 12px rgba(220, 38, 38, 0.3); } @media (max-width: 640px) { .author-card-wrapper { flex-direction: column; text-align: center; padding: 1.5rem; } .author-actions { justify-content: center; width: 100%; } .author-name, .author-loc, .author-label { justify-content: center; text-align: center; } }</style>
        <aside class="author-card-wrapper" aria-label="About the Author">
            <div class="author-img-box"><img src="/author.webp" alt="Pranav Sinha" onerror="this.onerror=null; this.src='https://ui-avatars.com/api/?name=Pranav+Sinha&background=10b981&color=fff&size=150';"></div>
            <div class="author-info">
                <span class="author-label">About the Author</span>
                <h2 class="author-name">Pranav Sinha <svg style="width:20px;height:20px;color:#3b82f6" fill="currentColor" viewBox="0 0 20 20"><path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"></path></svg></h2>
                <p class="author-title">Environmental Specialist & Climate Policy Expert</p>
                <p class="author-loc"><svg style="width:14px;height:14px" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"></path><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"></path></svg> Delhi, India</p>
                <div class="author-actions">
                    <a href="https://www.linkedin.com/in/pranav-sinha-a5002aa/" target="_blank" rel="noopener noreferrer" class="author-btn author-btn-in"><svg style="width:14px;height:14px" fill="currentColor" viewBox="0 0 24 24"><path d="M19 0h-14c-2.761 0-5 2.239-5 5v14c0 2.761 2.239 5 5 5h14c2.762 0 5-2.239 5-5v-14c0-2.761-2.238-5-5-5zm-11 19h-3v-11h3v11zm-1.5-12.268c-.966 0-1.75-.79-1.75-1.764s.784-1.764 1.75-1.764 1.75.79 1.75 1.764-.783 1.764-1.75 1.764zm13.5 12.268h-3v-5.604c0-3.368-4-3.113-4 0v5.604h-3v-11h3v1.765c1.396-2.586 7-2.777 7 2.476v6.759z"/></svg> LinkedIn</a>
                    <a href="mailto:pranavsinhain@gmail.com" class="author-btn author-btn-mail"><svg style="width:14px;height:14px" fill="currentColor" viewBox="0 0 24 24"><path d="M0 3v18h24v-18h-24zm21.518 2l-9.518 7.713-9.518-7.713h19.036zm-19.518 14v-11.817l10 8.104 10-8.104v11.817h-20z"/></svg> Email</a>
                </div>
            </div>
        </aside>
        """
        html = html.replace('{{AUTHOR_CARD}}', author_card_html)
        html = html.replace('{{RECOMMENDATIONS_HTML}}', rec_html_block)
    else:
        html = html.replace('{{AUTHOR_CARD}}', '')
        html = html.replace('{{RECOMMENDATIONS_HTML}}', '')

    return HTMLResponse(content=html, status_code=200)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
