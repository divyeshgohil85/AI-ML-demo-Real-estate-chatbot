# rag_chatbot/utils.py
import re
from bs4 import BeautifulSoup
import nltk

# Download punkt tokenizer for sentence splitting
nltk.download("punkt", quiet=True)
from nltk.tokenize import sent_tokenize

def clean_html(html: str) -> str:
    """
    Return cleaned plain text from HTML.
    Preserves URLs (do NOT remove them).
    """
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    # Remove unnecessary tags but keep URLs
    for tag in soup(["script", "style", "nav", "header", "footer", "iframe"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    text = re.sub(r"\s+", " ", text)  # collapse whitespace
    return text.strip()


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200, sentence_aware: bool = True):
    """
    Return a list of overlapping chunks from `text`.
    - chunk_size: max chars per chunk
    - overlap: chars to overlap between chunks
    - sentence_aware: tries to avoid breaking sentences
    """
    if not text:
        return []

    chunks = []

    if sentence_aware:
        sentences = sent_tokenize(text)
        current_chunk = []
        current_len = 0

        for s in sentences:
            s_len = len(s)
            if current_len + s_len <= chunk_size:
                current_chunk.append(s)
                current_len += s_len + 1  # plus space
            else:
                if current_chunk:
                    chunks.append(" ".join(current_chunk).strip())
                # Overlap: take last sentences that fit in overlap
                if overlap > 0:
                    overlap_sentences = []
                    overlap_len = 0
                    for prev_s in reversed(current_chunk):
                        if overlap_len + len(prev_s) <= overlap:
                            overlap_sentences.insert(0, prev_s)
                            overlap_len += len(prev_s) + 1
                        else:
                            break
                    current_chunk = overlap_sentences + [s]
                    current_len = sum(len(sent)+1 for sent in current_chunk)
                else:
                    current_chunk = [s]
                    current_len = s_len
        if current_chunk:
            chunks.append(" ".join(current_chunk).strip())
    else:
        # Fallback: simple char-based
        start = 0
        n = len(text)
        while start < n:
            end = min(start + chunk_size, n)
            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)
            start = end - overlap
            if start < 0:
                start = 0
            if start >= n:
                break

    return chunks
