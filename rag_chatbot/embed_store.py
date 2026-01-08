# rag_chatbot/embed_store.py
import os
import json
import hashlib
from uuid import uuid5, NAMESPACE_URL
from sentence_transformers import SentenceTransformer
import logging
from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams
from groq_manager import GroqManager, GroqJSONParseError

# -------------------- Logging --------------------
os.makedirs("logs", exist_ok=True)
log_file = "logs/vector_log.txt"
logger = logging.getLogger("vector_logger")
logger.setLevel(logging.INFO)
if logger.hasHandlers():
    logger.handlers.clear()
file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
file_handler.setFormatter(logging.Formatter(
    "%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S"
))
logger.addHandler(file_handler)
logging.getLogger("chromadb").setLevel(logging.WARNING)
logging.getLogger("sentence_transformers").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)

# -------------------- Build / Update Vector Store --------------------
def build_vector_store(json_path, site_name=None, chunk_size=1000, overlap=200, sentence_aware=True):
    """
    Build or update Qdrant vector store from JSON output of crawl.py
    """
    def log_info(msg):
        logger.info(msg)

    def log_error(msg):
        logger.error(msg)

    def print_and_log_error(msg):
        print(msg)
        log_error(msg)

    if not os.path.exists(json_path):
        msg = f"❌ JSON file not found: {json_path}"
        log_error(msg)
        raise FileNotFoundError(msg)

    log_info(f"📂 Reading JSON from: {json_path}")
    with open(json_path, "r", encoding="utf-8") as f:
        raw_data = f.read().strip()
    if not raw_data:
        msg = "❌ JSON file exists but is empty."
        log_error(msg)
        raise ValueError(msg)
    try:
        data = json.loads(raw_data)
    except json.JSONDecodeError as e:
        msg = f"❌ Invalid JSON syntax: {e}"
        log_error(msg)
        raise ValueError(msg)

    # Confirm structure
    if isinstance(data, dict):
        for key in ("data", "results", "properties", "items"):
            if key in data and isinstance(data[key], list):
                data = data[key]
                break

    if not isinstance(data, list) or len(data) == 0:
        msg = f"❌ JSON format invalid or empty: {json_path}"
        log_error(msg)
        raise ValueError(msg)

    log_info(f"🔍 Loaded {len(data)} records for embedding...")

    # Prepare Qdrant client
    domain_name = site_name or "default_site"
    client = QdrantClient(host="localhost", port=6333)
    collection_name = f"properties_{domain_name}"
    
    # Create collection if it doesn't exist
    try:
        client.get_collection(collection_name=collection_name)
        log_info(f"📊 Found existing collection: {collection_name}")
    except Exception as e:
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=384, distance=Distance.COSINE),
        )
        log_info(f"📊 Created new collection: {collection_name}")
        log_info(f"ℹ️  Collection info: {client.get_collection(collection_name=collection_name)}")

    # Existing URLs
    existing_urls = set()
    try:
        existing_points = client.scroll(collection_name=collection_name, limit=1000)
        if existing_points and existing_points[0]:
            existing_urls = {point.payload.get("source_url") for point in existing_points[0] if point.payload.get("source_url")}
        log_info(f"📊 Found {len(existing_urls)} existing URLs in collection")
    except Exception as e:
        log_info(f"⚠️ Could not fetch existing URLs: {e}")

    # Embedding model
    embedder = SentenceTransformer("all-MiniLM-L6-v2")

    structuring_model = os.getenv("GROQ_STRUCTURING_MODEL")
    summary_model = os.getenv("GROQ_SUMMARY_MODEL")
    groq = GroqManager(default_model=structuring_model or "meta-llama/llama-4-maverick-17b-128e-instruct")

    model_fallbacks = [m for m in [
        structuring_model,
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "llama3-70b-8192",
    ] if m]

    def call_groq_json_with_fallback(system, user):
        last_exc = None
        for m in model_fallbacks:
            try:
                return groq.chat_json(system=system, user=user, temperature=0, model=m), m
            except Exception as e:
                last_exc = e
                continue
        raise last_exc

    def call_groq_text_with_fallback(system, user):
        last_exc = None
        for m in [summary_model] + model_fallbacks if summary_model else model_fallbacks:
            try:
                return groq.chat_text(system=system, user=user, temperature=0, model=m), m
            except Exception as e:
                last_exc = e
                continue
        raise last_exc

    structure_system_prompt = (
        "You convert unstructured real-estate listing page content into a STRICT JSON object for a single listing. "
        "Return ONLY valid JSON (no markdown). Use null when unknown. "
        "Schema (exact keys): "
        "{"
        "title: string|null, "
        "price: string|null, "
        "location: string|null, "
        "sqft: string|null, "
        "size_layout: string|null, "
        "rera_number: string|null, "
        "amenities: array<string>, "
        "description: string|null, "
        "source_url: string, "
        "semantic_summary: string|null"
        "}."
    )

    summary_system_prompt = (
        "You generate a helpful semantic summary of a real-estate listing based strictly on the provided structured JSON. "
        "Write 2-5 sentences. Be factual. If important details are unknown, omit them."
    )

    added_count = 0
    skipped_duplicates = 0
    points = []
    structured_outputs = []

    structured_dir = os.path.join("output", "structured_json")
    os.makedirs(structured_dir, exist_ok=True)
    crawl_basename = os.path.splitext(os.path.basename(json_path))[0]

    for item in data:
        url = (item.get("url") or "").strip()
        raw_title = item.get("title") or ""
        raw_desc = item.get("description") or ""

        if not url:
            continue
        if url in existing_urls:
            skipped_duplicates += 1
            log_info(f"⏭️  Skipping duplicate URL: {url}")
            continue

        property_id = hashlib.sha256(url.encode("utf-8")).hexdigest()

        try:
            existing_count = client.count(
                collection_name=collection_name,
                count_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="property_id",
                            match=models.MatchValue(value=property_id),
                        )
                    ]
                ),
                exact=True,
            ).count
        except Exception:
            existing_count = 0

        if existing_count > 0:
            skipped_duplicates += 1
            existing_urls.add(url)
            log_info(f"⏭️  Skipping existing property_id (already embedded): {url}")
            continue

        page_text = (raw_title + "\n\n" + raw_desc).strip()
        if not page_text:
            continue

        structure_user_prompt = (
            "Convert the following page content into the JSON schema. "
            "If the page is not a real-estate listing, still output the schema with null/empty fields.\n\n"
            f"source_url: {url}\n\n"
            f"page_content:\n{page_text}"
        )

        try:
            listing, used_model = call_groq_json_with_fallback(structure_system_prompt, structure_user_prompt)
        except GroqJSONParseError as e:
            raw = (e.raw_text or "").strip()
            snippet = raw[:2000] + ("... [truncated]" if len(raw) > 2000 else "")
            print_and_log_error(f"❌ Groq JSON parse failed for URL: {url}")
            print_and_log_error(f"   Model: {e.model}")
            print_and_log_error(f"   Raw response snippet: {snippet}")

            structured_outputs.append(
                {
                    "title": raw_title,
                    "url": url,
                    "description": raw_desc,
                }
            )
            continue
        except Exception as e:
            print_and_log_error(f"❌ Groq request failed for URL: {url}")
            print_and_log_error(f"   Error: {type(e).__name__}: {str(e)}")

            structured_outputs.append(
                {
                    "title": raw_title,
                    "url": url,
                    "description": raw_desc,
                }
            )
            continue

        if not isinstance(listing, dict):
            continue

        listing["url"] = url
        listing["source_url"] = url

        has_property_details = False
        try:
            if listing.get("price"):
                has_property_details = True
            elif listing.get("location"):
                has_property_details = True
            elif listing.get("sqft"):
                has_property_details = True
            elif listing.get("size_layout"):
                has_property_details = True
            elif listing.get("rera_number"):
                has_property_details = True
            else:
                amenities_val_check = listing.get("amenities")
                if isinstance(amenities_val_check, list) and any(str(a).strip() for a in amenities_val_check):
                    has_property_details = True
        except Exception:
            has_property_details = False

        if not has_property_details:
            structured_outputs.append(
                {
                    "title": raw_title,
                    "url": url,
                    "description": raw_desc,
                }
            )
            continue

        if not (listing.get("semantic_summary") and str(listing.get("semantic_summary")).strip()):
            try:
                listing["semantic_summary"], _summary_model_used = call_groq_text_with_fallback(
                    summary_system_prompt,
                    json.dumps(listing, ensure_ascii=False),
                )
            except Exception:
                listing["semantic_summary"] = None

        structured_outputs.append(listing)

        amenities_val = listing.get("amenities")
        if not isinstance(amenities_val, list):
            amenities_val = []

        size_layout_text = "\n".join(
            [str(v).strip() for v in [listing.get("sqft"), listing.get("size_layout")] if v and str(v).strip()]
        ).strip()

        chunks_by_type = {
            "title": listing.get("title"),
            "description": listing.get("description"),
            "location": listing.get("location"),
            "price": (f"Price: {listing.get('price')}" if listing.get("price") else None),
            "amenities": ("Amenities:\n" + "\n".join([str(a).strip() for a in amenities_val if str(a).strip()]) if amenities_val else None),
            "size_layout": ("Size/Layout:\n" + size_layout_text if size_layout_text else None),
            "semantic_summary": listing.get("semantic_summary"),
        }

        created = 0
        for chunk_type, raw_text in chunks_by_type.items():
            if not raw_text:
                continue
            text = str(raw_text).strip()
            if not text:
                continue

            embedding = embedder.encode(text, show_progress_bar=False).tolist()
            point_id = str(uuid5(NAMESPACE_URL, f"{property_id}:{chunk_type}"))
            points.append(
                {
                    "id": point_id,
                    "vector": embedding,
                    "payload": {
                        "property_id": property_id,
                        "chunk_type": chunk_type,
                        "source_url": url,
                        "raw_text": text,
                    },
                }
            )
            created += 1

            if len(points) >= 100:
                try:
                    client.upsert(collection_name=collection_name, points=points, wait=True)
                    points = []
                except Exception as e:
                    log_error(f"❌ Error upserting batch: {e}")
                    raise

        existing_urls.add(url)
        added_count += created

    # Upload any remaining points
    if points:
        try:
            client.upsert(
                collection_name=collection_name,
                points=points,
                wait=True
            )
            log_info(f"✅ Successfully uploaded {len(points)} points to collection")
        except Exception as e:
            log_error(f"❌ Error upserting final batch: {e}")
            raise

    log_info(f"✅ Added {added_count} new embeddings for {domain_name}")
    if skipped_duplicates > 0:
        log_info(f"⏭️ Skipped {skipped_duplicates} duplicate URLs")

    try:
        collection_info = client.get_collection(collection_name)
        log_info(f"📊 Total vectors in collection: {collection_info.vectors_count}")
    except Exception as e:
        log_info(f"⚠️ Could not get collection count: {e}")

    # Reload cache
    try:
        from rag_chatbot.chatbot_vector import force_reload_for_site
        force_reload_for_site(domain_name)
        log_info(f"🔄 Cache force-reloaded for site: {domain_name}")
    except Exception as e:
        log_info(f"⚠️ Could not reload cache: {e}")
       
    if added_count == 0 and skipped_duplicates == 0:
        log_info("⚠️ No valid text found — verify JSON content.")

    combined_structured_path = os.path.join(structured_dir, f"{crawl_basename}__structured_listings.json")
    try:
        with open(combined_structured_path, "w", encoding="utf-8") as wf:
            json.dump(structured_outputs, wf, ensure_ascii=False, indent=2)
        log_info(f"🧾 Wrote structured JSON file: {combined_structured_path} (count={len(structured_outputs)})")
    except Exception as write_err:
        print_and_log_error(f"⚠️ Could not write combined structured JSON file: {write_err}")

    return added_count







