# 🏡 AI Real Estate Chatbot

A sophisticated RAG (Retrieval-Augmented Generation) powered chatbot that crawls real estate websites and provides intelligent property search capabilities using vector databases and LLMs.

## 🌟 Features

- **🕷️ Intelligent Web Crawling**: Scrapes real estate websites with dynamic content support
- **🔍 Semantic Search**: Advanced vector search using Qdrant database
- **🤖 AI-Powered Responses**: Context-aware answers using Groq LLM
- **📱 Responsive Design**: Mobile-first responsive UI
- **🗂️ Multi-Domain Support**: Handle multiple real estate websites
- **💬 Chat Management**: Persistent chat sessions with PostgreSQL + JSON backup
- **📍 Location-Aware Search**: Intelligent location filtering and property matching
- **💰 Budget Parsing**: Natural language budget understanding
- **🔐 Secure**: API key management and data protection

## 🏗️ Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   Web Frontend  │    │   Flask Backend  │    │  Vector Store   │
│                 │    │                  │    │                 │
│ • Responsive UI │◄──►│ • REST API       │◄──►│ • Qdrant DB     │
│ • Chat Interface│    │ • Session Mgmt   │    │ • Embeddings    │
│ • Domain Mgmt   │    │ • Crawling Logic │    │ • Search Index  │
└─────────────────┘    └──────────────────┘    └─────────────────┘
         │                       │                       │
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   Web Crawler    │    │   LLM Interface  │    │  Embedding Model│
│                 │    │                  │    │                 │
│ • BeautifulSoup  │    │ • Groq API       │    │ • Sentence-Trans│
│ • Playwright     │    │ • JSON Parsing   │    │ • MiniLM-L6-v2  │
│ • Async Processing│   │ • Fallback Logic │    │ • 384-dim vectors│
└─────────────────┘    └──────────────────┘    └─────────────────┘
```

## 🚀 Quick Start

### Prerequisites

- Python 3.8+
- Qdrant Server running on `localhost:6333`
- Groq API Key

### Installation

1. **Clone the Repository**
   ```bash
   git clone <repository-url>
   cd real-estate-chatbot
   ```

2. **Create Virtual Environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Setup Environment Variables**
   ```bash
   cp .env.example .env
   # Edit .env with your API keys
   ```

5. **Start Qdrant Server**
   ```bash
   docker run -p 6333:6333 qdrant/qdrant
   # Or install locally: https://qdrant.tech/documentation/
   ```

6. **Run the Application**
   ```bash
   python app.py
   ```

7. **Open Browser**
   Navigate to `http://127.0.0.1:5000`

## 🔧 Configuration

### Environment Variables (.env)

```env
# Groq API
GROQ_API_KEY=your_groq_api_key_here
GROQ_STRUCTURING_MODEL=meta-llama/llama-4-maverick-17b-128e-instruct


# Database (Optional - for advanced features)
PG_HOST=localhost
PG_DB=real_estate_db
PG_USER=postgres
PG_PASS=password
PG_PORT=5432
```

## 📚 Usage Guide

### 1. Crawling a Website

1. Enter the real estate website URL (e.g., `https://prycoons.com`)
2. Set the maximum number of pages to crawl
3. Click "Crawl Website"
4. Wait for the process to complete

### 2. Asking Questions

Once crawling is complete, you can ask natural language questions:

- **Property Search**: "Show 3BHK properties in Satellite under 2 crore"
- **Location Queries**: "What properties are available in Gota?"
- **Budget Questions**: "Find apartments under 80 lakh"


### 3. Chat Management

- **New Chat**: Start a fresh conversation for a different website
- **Chat History**: View previous conversations
- **Domain Locking**: Each chat is locked to a specific domain

## 🛠️ Technical Stack

### Backend

- **Flask**: Web framework and API server
- **Qdrant**: Vector database for semantic search
- **Sentence Transformers**: Text embeddings (all-MiniLM-L6-v2)
- **Groq**: LLM for response generation
- **BeautifulSoup4**: HTML parsing
- **Playwright**: Dynamic content rendering
- **PostgreSQL**: Session persistence (optional)

### Frontend

- **HTML5/CSS3**: Modern responsive design
- **JavaScript**: Interactive chat interface
- **Font Awesome**: Icons
- **Google Fonts**: Typography (Inter)

### AI/ML

- **RAG Architecture**: Retrieval-Augmented Generation
- **Vector Search**: Cosine similarity search
- **Natural Language Processing**: Budget and location extraction
- **Context-Aware Responses**: LLM with retrieved context

## 📁 Project Structure

```
real-estate-chatbot/
├── app.py                          # Main Flask application
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment template
├── .gitignore                      # Git ignore rules
├── README.md                       # This file
├── static/
│   ├── css/
│   │   └── style.css              # Responsive styles
│   └── js/
│       ├── chat.js                # Chat functionality
│       └── notifications.js       # Toast notifications
├── templates/
│   └── index.html                  # Main UI template
├── rag_chatbot/
│   ├── chatbot_vector.py          # RAG query engine
│   ├── embed_store.py             # Vector database builder
│   ├── groq_manager.py            # LLM interface
│   └── utils.py                   # Utility functions
├── output/                        # Crawled data (gitignored)
├── logs/                          # Application logs (gitignored)
└── qdrant_db/                     # Vector database (gitignored)
```

## 🔍 Key Features Explained

### RAG Implementation

1. **Data Ingestion**: Web pages → Structured JSON → Vector embeddings
2. **Vector Storage**: Qdrant stores 384-dimensional embeddings with metadata
3. **Query Processing**: User query → Location extraction → Vector search
4. **Response Generation**: Retrieved context → LLM → Natural answer

### Multi-Modal Data Processing

Each property is broken into searchable chunks:
- **Title**: Property name and type
- **Description**: Detailed property information
- **Location**: Area and landmark information
- **Price**: Cost and budget details
- **Amenities**: Features and facilities

### Intelligent Search

- **Semantic Search**: Find properties by meaning, not just keywords
- **Location Filtering**: Precise area-based filtering
- **Budget Understanding**: Natural language budget parsing
- **Property Matching**: Smart property name recognition

## 🚦 API Endpoints

### POST `/crawl`
Crawl a real estate website and build vector database.

```json
{
  "url": "https://example.com",
  "max_pages": 20,
  "session_id": "uuid"
}
```

### POST `/query`
Ask questions about crawled properties.

```json
{
  "question": "Show 3BHK in Satellite under 2 crore",
  "session_id": "uuid"
}
```

### GET `/get_chats`
List all chat sessions.

### POST `/new_chat`
Create a new chat session.

## 🔒 Security Features

- **API Key Protection**: Environment variable storage
- **Input Validation**: URL and query sanitization
- **Session Isolation**: Separate chats per domain
- **Data Privacy**: No personal data storage
- **Rate Limiting**: Built-in retry logic for APIs

## 🐛 Troubleshooting

### Common Issues

1. **Qdrant Connection Failed**
   ```bash
   # Ensure Qdrant is running
   docker run -p 6333:6333 qdrant/qdrant
   ```

2. **Groq API Rate Limit**
   - Wait for rate limit to reset
   - Check API key validity

3. **Crawling Fails**
   - Verify website accessibility
   - Check robots.txt compliance

4. **No Search Results**
   - Ensure website was crawled successfully
   - Check vector database population
   - Verify query relevance

### Debug Mode

Enable debug logging:
```bash
export FLASK_ENV=development
python app.py
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request


##  Acknowledgments

- **Qdrant**: High-performance vector database
- **Groq**: Fast LLM inference
- **Sentence Transformers**: Quality embeddings
- **Flask**: Web framework
- **Playwright**: Browser automation

##  Support

For questions and support:
- Create an issue on GitHub
- Check the troubleshooting section
- Review the API documentation

---

