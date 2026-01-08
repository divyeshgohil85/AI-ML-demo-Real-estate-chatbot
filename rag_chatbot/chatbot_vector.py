import os
import json
import gc
import time
import os
import hashlib
from sentence_transformers import SentenceTransformer
from groq import Groq, GroqError
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams
from qdrant_client.models import PointStruct



# ==========================================================
# Initialization (Base)
# ==========================================================
load_dotenv()
groq_api_key = os.getenv("GROQ_API_KEY")

try:
    if not groq_api_key:
        print("⚠️ GROQ_API_KEY not found in environment variables")
        groq_client = None
    else:
        groq_client = Groq(api_key=groq_api_key)
        print("✅ Groq client initialized successfully")
except Exception as e:
    print(f"⚠️ Failed to initialize Groq client: {e}")
    groq_client = None

model = SentenceTransformer("all-MiniLM-L6-v2")


# ADD THESE 3 LINES:
_cached_site = None
_cached_collection = None
_cached_client = None

# --------------------------
# Debug helpers (paste here)
# --------------------------
def debug_query_retrieval(query, site_name="default", n_results=100):
    """
    Print top retrieval results (metadatas, distances, snippets) for a query.
    """
    coll, resolved = load_collection(site_name)
    print(f"[DEBUG] site_name={site_name}, resolved_site={resolved}")
    try:
        total = coll.count()
    except Exception as e:
        print("[DEBUG] coll.count() failed:", e)
        total = "UNKNOWN"
    print("[DEBUG] collection_count:", total)

    emb = model.encode(query, show_progress_bar=False).tolist()
    try:
        res = coll.query(query_embeddings=[emb], n_results=n_results)
    except Exception as e:
        print("[DEBUG] coll.query() failed:", e)
        return None

    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    dists = res.get("distances", [[]])[0] if "distances" in res else None

    for i, (m, d) in enumerate(zip(metas, docs)):
        url = m.get("url", "") if isinstance(m, dict) else str(m)
        title = m.get("title", "") if isinstance(m, dict) else ""
        distval = (dists[i] if dists else "NA")
        snippet = (d[:400] + "...") if len(d) > 400 else d
        print(f"[RANK {i}] dist={distval} url={url} title={title}")
        print("   snippet:", snippet.replace("\n", " ")[:400])
    return res


def find_by_url(url, site_name="default"):
    """
    Look up exact url in the collection and print stored document/snippet and metadata.
    """
    coll, resolved = load_collection(site_name)
    print(f"[FIND] site_name={site_name}, resolved={resolved}")
    try:
        all_data = coll.get()
    except Exception as e:
        print("[FIND] coll.get() failed:", e)
        return None

    metas = all_data.get("metadatas", [])
    docs = all_data.get("documents", [])
    ids = all_data.get("ids", [])

    matches = []
    for i, m in enumerate(metas):
        if not m: 
            continue
        murl = (m.get("url","") or "").rstrip("/")
        if murl == url.rstrip("/"):
            matches.append((ids[i], m, docs[i]))

    print("Found matches:", len(matches))
    for mid, meta, doc in matches:
        print("ID:", mid)
        print("META:", meta)
        snippet = (doc[:800] + "...") if len(doc) > 800 else doc
        print("DOC snippet:", snippet.replace("\n", " ")[:1000])
    return matches





def force_reload_for_site(site_name):
    """
    Invalidate in-memory cache AND close ChromaDB client connection.
    """
    global _cached_site, _cached_collection, _cached_client
    
    # Close existing client if any
    if _cached_client is not None:
        try:
            del _cached_client
        except:
            pass
    
    # Clear cache
    _cached_site = None
    _cached_collection = None
    _cached_client = None
    
    # Force garbage collection
    gc.collect()
    
    print(f"🔄 Force reloaded collection cache for site: {site_name}")




# ==========================================================
# Qdrant Client Management
# ==========================================================
def get_qdrant_client():
    """Get or create a Qdrant client."""
    global _cached_client
    if _cached_client is None:
        _cached_client = QdrantClient(host="localhost", port=6333)
    return _cached_client

# ==========================================================
# Collection Management
# ==========================================================
def get_latest_site_name():
    """For Qdrant, we'll use a different approach since we don't have folders.
    This function is kept for compatibility but returns 'default'."""
    return "default"




def load_collection(site_name=None):
    """
    Loads a Qdrant collection with proper caching.
    In Qdrant, we'll use site_name as part of the collection name.
    """
    global _cached_site, _cached_collection, _cached_client
    
    if not site_name:
        raise ValueError("❌ site_name is required.")

    # For Qdrant, we'll use site_name as part of the collection name
    collection_name = f"properties_{site_name}"
    
    # Return cached collection if same site and cache exists
    if _cached_site == site_name and _cached_collection is not None and _cached_client is not None:
        try:
            # Verify the collection still exists
            _cached_client.get_collection(collection_name=collection_name)
            print(f"♻️ Using cached Qdrant collection: {collection_name}")
            return _cached_collection, site_name
        except Exception as e:
            print(f"⚠️ Cached collection error, reinitializing: {e}")
    
    print(f"💾 Loading Qdrant collection: {collection_name}")
    
    try:
        # Initialize Qdrant client
        client = QdrantClient(host="localhost", port=6333)
        
        # Check if collection exists, if not create it
        try:
            # Check if collection exists
            collection_info = client.get_collection(collection_name=collection_name)
            print(f"✅ Found existing collection: {collection_name}")
            
            # Get collection statistics
            try:
                stats = client.count(
                    collection_name=collection_name,
                    exact=True
                )
                print(f"📊 Total vectors in collection: {stats.count}")
            except Exception as e:
                print(f"⚠️ Could not get collection count: {e}")
                
        except Exception as e:
            # Collection doesn't exist, create it
            print(f"ℹ️ Creating new collection: {collection_name}")
            client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=384, distance=Distance.COSINE),
            )
            print(f"✅ Created new collection: {collection_name}")
        
        # Update cache
        _cached_client = client
        _cached_collection = collection_name
        _cached_site = site_name
        
        return collection_name, site_name
        
    except Exception as e:
        error_msg = f"❌ Error initializing Qdrant collection: {str(e)}"
        print(error_msg)
        if 'collection_info' in locals():
            print(f"ℹ️ Collection info: {collection_info}")
        raise Exception(error_msg)
        collections = client.get_collections()
        collection_names = [col.name for col in collections.collections]
        
        if collection_name not in collection_names:
            # Create collection if it doesn't exist
            client.create_collection(
                collection_name=collection_name,
                vectors_config={
                    "text": models.VectorParams(
                        size=EMBEDDING_DIM,
                        distance=models.Distance.COSINE
                    )
                }
            )
            print(f"✅ Created new Qdrant collection: {collection_name}")
        
        _cached_collection = collection_name
        _cached_site = site_name
        
        print(f"✅ Qdrant collection loaded: {collection_name}")
        return collection_name, site_name
        
    except Exception as e:
        print(f"❌ Failed to load Qdrant collection: {e}")
        raise


def _extract_location_from_query(query: str):
    try:
        if groq_client is None:
            return None

        completion = groq_client.chat.completions.create(
            model=os.getenv("GROQ_QUERY_LOCATION_MODEL") or "meta-llama/llama-4-scout-17b-16e-instruct",
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract the location/area/city/locality the user is asking for in a real-estate search query. "
                        "If no specific location is mentioned, return an empty string. "
                        "Return ONLY the location name as plain text (no JSON, no extra words)."
                    ),
                },
                {"role": "user", "content": query},
            ],
        )

        text = (completion.choices[0].message.content or "").strip()
        if not text:
            return None
        if text.lower() in {"none", "null", "n/a", "na", "no", "unknown", "not specified", ""}:
            return None

        text = text.strip().strip('"').strip("'").strip()
        return text or None
    except Exception as e:
        print(f"⚠️ Location extraction failed: {e}")
        return None


# ==========================================================
# Main Chatbot Logic
# ==========================================================
def answer_query(query, site_name="default", n_results=25):
    """Main chatbot function — answers queries using the latest crawled site's data."""
    collection_name, resolved_site = load_collection(site_name)
    client = get_qdrant_client()

    print(f"🧠 Query: {query}")

    try:
        # Get the collection count
        count_res = client.count(collection_name=collection_name, exact=True)
        collection_count = count_res.count
        print(f" Total vectors in collection: {collection_count}")
        if collection_count == 0:
            return f"Sorry, the database for {resolved_site} is empty. Please crawl the website first."
    except Exception as e:
        print(f" Could not get collection info: {e}")
        return f"Error: Could not access the database. Please try again later."

    location_from_user = _extract_location_from_query(query)
    property_ids_filter = None

    if location_from_user:
        try:
            location_embedding = model.encode(location_from_user, show_progress_bar=False).tolist()
            loc_limit = max(10, min(int(n_results) * 3, 80))
            loc_results = client.query_points(
                collection_name=collection_name,
                query=location_embedding,
                limit=loc_limit,
                with_payload=True,
                with_vectors=False,
                query_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="chunk_type",
                            match=models.MatchValue(value="location"),
                        )
                    ]
                ),
            )

            ids = []
            for hit in (loc_results.points or []):
                payload = hit.payload or {}
                pid = payload.get("property_id")
                if pid and pid not in ids:
                    ids.append(pid)

            if ids:
                property_ids_filter = models.Filter(
                    should=[
                        models.FieldCondition(
                            key="property_id",
                            match=models.MatchValue(value=pid),
                        )
                        for pid in ids
                    ]
                )
            else:
                return f"Sorry, I couldn't find any properties in '{location_from_user}' for {resolved_site}."
        except Exception as e:
            print(f"⚠️ Location-based filtering failed: {e}")

    query_embedding = model.encode(query, show_progress_bar=False).tolist()

    search_limit = max(10, min(int(n_results) * 2, 60))
    search_results = client.query_points(
        collection_name=collection_name,
        query=query_embedding,
        limit=search_limit,
        with_payload=True,
        with_vectors=False,
        query_filter=property_ids_filter,
    )

    combined_docs = []
    for hit in (search_results.points or []):
        payload = hit.payload or {}
        raw_text = payload.get("raw_text")
        if not raw_text:
            raw_text = payload.get("text")

        source_url = payload.get("source_url")
        if not source_url:
            source_url = payload.get("url")

        chunk_type = payload.get("chunk_type")
        if not chunk_type:
            chunk_type = "legacy"

        property_id = payload.get("property_id")
        if not property_id and source_url:
            property_id = hashlib.sha256(source_url.encode("utf-8")).hexdigest()

        if not (raw_text and str(raw_text).strip()):
            continue

        combined_docs.append(
            {
                "property_id": property_id or "",
                "chunk_type": chunk_type or "",
                "source_url": source_url or "",
                "raw_text": str(raw_text).strip(),
                "score": hit.score,
            }
        )

    if not combined_docs:
        return f"Sorry, I couldn't find any property information matching your query for {resolved_site}."

    combined_docs_strings = []
    for d in combined_docs:
        combined_docs_strings.append(
            f"property_id: {d.get('property_id','')}\nchunk_type: {d.get('chunk_type','')}\nsource_url: {d.get('source_url','')}\ntext: {d.get('raw_text','')}"
        )

    filtered_docs = combined_docs_strings

    # ======================================================
    # Flexible System Prompt
    # ======================================================
    location_warning = f"CRITICAL LOCATION RULE: user asked about '{location_from_user}'." if location_from_user else ""
    MAX_CONTEXT_CHARS = 80000
    MAX_DOC_CHARS = 3000

    truncated_docs = [doc[:MAX_DOC_CHARS]+"... [truncated]" if len(doc)>MAX_DOC_CHARS else doc for doc in filtered_docs]
    context_parts = []
    total_chars = 0
    for doc in truncated_docs:
        doc_with_separator = f"\n\n---\n\n{doc}"
        if total_chars + len(doc_with_separator) > MAX_CONTEXT_CHARS:
            break
        context_parts.append(doc)
        total_chars += len(doc_with_separator)
    context = "\n\n---\n\n".join(context_parts)

    system_prompt = (
        "You are a helpful real estate assistant. Follow these rules:\n\n"
        "1. ONLY answer questions about real estate: properties, locations, prices, and amenities.\n"
        "2. If the user asks a vague property query (e.g., 'property', 'abc property'), respond using all relevant context available.\n"
        "3. If the user asks about a specific property not in the context, politely say you don’t have information.\n"
        "4. Do NOT hallucinate or invent any property details, prices, amenities, or locations not present in the context.\n"
        "5. Location rules: if user specifies location, only show properties matching that location. Otherwise, provide relevant properties without strict filtering.\n"
        "6. If the query is clearly unrelated to real estate (not a greeting or small casual word), Then dont answer that and politely say in your own way that you are a real estate assistant and You can only help with property information, locations, prices, and amenities.\n"
        "7. Do not make up any property by yourself, If you dont have many properties then politely say you dont have but dont make fake properties.\n"
        "8. Add some extra lines by yourself also while answering just like a real estate assistant.\n"
        "9. Be friendly, helpful, and factual. Avoid being overly rigid for vague real estate queries.\n\n"
        "10. Use light, professional emojis where appropriate (e.g., 🏡 📍 💰 ✨) to make responses feel warm and friendly.\n"
        "11. Dont start every coinversation with Hello! 😊 I'm happy to help you understand\n"
        "12. Dont give property links in responses.\n"
         f"{location_warning}"
    )
    user_message = (
        f"Here is the context from the database:\n\n"
        f"{context}\n\n"
        f"---\n\n"
        f"User Query: {query}\n"
        f"Detected Budget: {'N/A'} (type={'none'})\n\n"
        f"IMPORTANT: Answer using ONLY the information provided. Do not make up details."
    )

    max_retries = 3
    retry_delay = 2
    if groq_client is None:
        return "⚠️ Groq client is not properly configured. Please check your GROQ_API_KEY in the .env file."
        
    for attempt in range(max_retries):
        try:
            completion = groq_client.chat.completions.create(
                model="meta-llama/llama-4-scout-17b-16e-instruct",
                temperature=0.1,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
            )
            answer = completion.choices[0].message.content.strip()
            return answer
        except Exception as e:
            # 🔥 SHOW REAL ERROR FROM GROQ (VERY IMPORTANT)
            print("🔥 RAW GROQ ERROR:", e)

            error_str = str(e).lower()

            if "rate limit" in error_str or "429" in error_str or "rate_limit" in error_str:
                if attempt < max_retries - 1:
                    wait_time = retry_delay * (2 ** attempt)
                    print(f"⏳ Rate limit hit. Waiting {wait_time}s before retry {attempt+1}/{max_retries}...")
                    time.sleep(wait_time)
                    continue
                else:
                    return "⚠️ Rate limit reached. Please wait a moment and try again."
            else:
                raise
