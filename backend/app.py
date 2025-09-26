from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, validator
from typing import List, Dict, Any, Optional
import uvicorn
import json
import logging
import uuid
from datetime import datetime

from backend import (
    ticket_database, 
    chat_service, 
    system_metrics,
    TicketPriority,
    TicketCategory,
    TicketStatus
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# FastAPI app configuration
app = FastAPI(
    title="Enterprise Ticket Management System",
    description="Production-grade ticket management with AI-powered assistance",
    version="2.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production: specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request/Response Models
class TicketCreateRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=200, description="Ticket title")
    description: str = Field(..., min_length=10, max_length=2000, description="Detailed description")
    priority: str = Field(..., description="Ticket priority")
    category: str = Field(..., description="Ticket category")
    assignee: Optional[str] = Field(None, description="Assigned team member")
    tags: Optional[List[str]] = Field(default_factory=list, description="Ticket tags")
    
    @validator('priority')
    def validate_priority(cls, v):
        valid_priorities = [p.value for p in TicketPriority]
        if v not in valid_priorities:
            raise ValueError(f'Priority must be one of: {valid_priorities}')
        return v
    
    @validator('category')
    def validate_category(cls, v):
        valid_categories = [c.value for c in TicketCategory]
        if v not in valid_categories:
            raise ValueError(f'Category must be one of: {valid_categories}')
        return v

class TicketUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    assignee: Optional[str] = None
    resolution_help: Optional[str] = None
    tags: Optional[List[str]] = None

class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    session_id: Optional[str] = Field(default_factory=lambda: str(uuid.uuid4()))

class APIResponse(BaseModel):
    success: bool
    data: Optional[Any] = None
    message: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)

# Dependency injection
async def get_ticket_database():
    return ticket_database

async def get_chat_service():
    return chat_service

async def get_system_metrics():
    return system_metrics

# API Endpoints
@app.get("/", response_model=APIResponse)
async def root():
    """Root endpoint with API information"""
    return APIResponse(
        success=True,
        data={
            "service": "Enterprise Ticket Management System",
            "version": "2.0.0",
            "status": "operational",
            "endpoints": {
                "tickets": "/api/tickets",
                "chat": "/api/chat",
                "metrics": "/api/metrics",
                "dashboard": "/dashboard"
            }
        },
        message="API is running successfully"
    )

@app.get("/api/tickets", response_model=APIResponse)
async def get_tickets(
    limit: int = Query(10, ge=1, le=100, description="Number of tickets to return"),
    status: Optional[str] = Query(None, description="Filter by status"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    db = Depends(get_ticket_database)
):
    """Get tickets with optional filtering"""
    try:
        if limit <= 5:
            tickets = await db.get_latest_tickets(limit)
        else:
            tickets = await db.get_all_tickets()
            tickets = sorted(tickets, key=lambda t: t.created_at, reverse=True)[:limit]
        
        # Apply filters
        if status:
            tickets = [t for t in tickets if t.status.value.lower() == status.lower()]
        if priority:
            tickets = [t for t in tickets if t.priority.value.lower() == priority.lower()]
        
        tickets_data = [ticket.to_dict() for ticket in tickets]
        
        return APIResponse(
            success=True,
            data={
                "tickets": tickets_data,
                "count": len(tickets_data),
                "filters_applied": {
                    "limit": limit,
                    "status": status,
                    "priority": priority
                }
            }
        )
    
    except Exception as e:
        logger.error(f"Error fetching tickets: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch tickets")

@app.get("/api/tickets/{ticket_id}", response_model=APIResponse)
async def get_ticket(ticket_id: str, db = Depends(get_ticket_database)):
    """Get a specific ticket by ID"""
    try:
        ticket = await db.get_ticket_by_id(ticket_id)
        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found")
        
        return APIResponse(
            success=True,
            data={"ticket": ticket.to_dict()}
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching ticket {ticket_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch ticket")

@app.post("/api/tickets", response_model=APIResponse)
async def create_ticket(
    ticket_request: TicketCreateRequest,
    db = Depends(get_ticket_database)
):
    """Create a new ticket"""
    try:
        ticket_data = {
            "title": ticket_request.title,
            "description": ticket_request.description,
            "priority": ticket_request.priority,
            "category": ticket_request.category,
            "assignee": ticket_request.assignee or "Unassigned",
            "tags": ticket_request.tags
        }
        
        new_ticket = await db.create_ticket(ticket_data)
        
        logger.info(f"Created new ticket: {new_ticket.id}")
        
        return APIResponse(
            success=True,
            data={"ticket": new_ticket.to_dict()},
            message=f"Ticket {new_ticket.id} created successfully"
        )
    
    except Exception as e:
        logger.error(f"Error creating ticket: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to create ticket")

@app.put("/api/tickets/{ticket_id}", response_model=APIResponse)
async def update_ticket(
    ticket_id: str,
    update_request: TicketUpdateRequest,
    db = Depends(get_ticket_database)
):
    """Update an existing ticket"""
    try:
        # Only include non-None values in updates
        updates = {k: v for k, v in update_request.dict().items() if v is not None}
        
        if not updates:
            raise HTTPException(status_code=400, detail="No valid updates provided")
        
        updated_ticket = await db.update_ticket(ticket_id, updates)
        if not updated_ticket:
            raise HTTPException(status_code=404, detail="Ticket not found")
        
        logger.info(f"Updated ticket: {ticket_id}")
        
        return APIResponse(
            success=True,
            data={"ticket": updated_ticket.to_dict()},
            message=f"Ticket {ticket_id} updated successfully"
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating ticket {ticket_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to update ticket")

@app.post("/api/chat/stream")
async def chat_stream(
    request: ChatMessageRequest,
    chat_svc = Depends(get_chat_service)
):
    """Stream chat responses with Server-Sent Events"""
    
    async def generate_stream():
        try:
            async for chunk in chat_svc.process_message_stream(
                request.message, 
                request.session_id
            ):
                yield f"data: {chunk}\n\n"
                
        except Exception as e:
            error_response = json.dumps({
                "type": "error",
                "content": f"An error occurred: {str(e)}",
                "timestamp": datetime.utcnow().isoformat()
            })
            yield f"data: {error_response}\n\n"
    
    return StreamingResponse(
        generate_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Cache-Control"
        }
    )

@app.post("/api/chat", response_model=APIResponse)
async def chat_simple(
    request: ChatMessageRequest,
    chat_svc = Depends(get_chat_service)
):
    """Simple chat endpoint (non-streaming)"""
    try:
        full_response = ""
        async for chunk_data in chat_svc.process_message_stream(request.message, request.session_id):
            chunk = json.loads(chunk_data)
            if chunk.get("type") == "chunk":
                full_response += chunk.get("content", "")
        
        return APIResponse(
            success=True,
            data={
                "response": full_response.strip(),
                "session_id": request.session_id
            }
        )
    
    except Exception as e:
        logger.error(f"Error in chat: {str(e)}")
        raise HTTPException(status_code=500, detail="Chat service error")

@app.get("/api/metrics", response_model=APIResponse)
async def get_metrics(metrics_svc = Depends(get_system_metrics)):
    """Get comprehensive system metrics"""
    try:
        stats = await metrics_svc.get_system_statistics()
        
        return APIResponse(
            success=True,
            data=stats
        )
    
    except Exception as e:
        logger.error(f"Error fetching metrics: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch metrics")

@app.get("/health")
async def health_check():
    """Production health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "2.0.0",
        "components": {
            "database": "operational",
            "chat_service": "operational",
            "metrics": "operational"
        }
    }

@app.get("/dashboard", response_class=HTMLResponse)
async def get_dashboard():
    """Production dashboard with enhanced UI"""
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Enterprise Ticket Management</title>
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet">
        <style>
            * {
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }

            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', sans-serif;
                background: #000000;
                color: #ffffff;
                min-height: 100vh;
                line-height: 1.5;
            }

            .container {
                max-width: 1600px;
                margin: 0 auto;
                padding: 24px;
            }

            .header {
                background: linear-gradient(135deg, #111111 0%, #1a1a1a 100%);
                padding: 48px 32px;
                border-radius: 16px;
                margin-bottom: 32px;
                border: 1px solid #222222;
                text-align: center;
                position: relative;
                overflow: hidden;
            }

            .header::before {
                content: '';
                position: absolute;
                top: 0;
                left: 0;
                right: 0;
                height: 2px;
                background: linear-gradient(90deg, #ffffff 0%, #888888 50%, #ffffff 100%);
            }

            .header h1 {
                font-size: 3.5rem;
                font-weight: 800;
                margin-bottom: 16px;
                letter-spacing: -0.02em;
            }

            .header .subtitle {
                font-size: 1.25rem;
                color: #aaaaaa;
                font-weight: 400;
            }

            .metrics-grid {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
                gap: 24px;
                margin-bottom: 40px;
            }

            .metric-card {
                background: linear-gradient(135deg, #111111 0%, #1a1a1a 100%);
                border: 1px solid #222222;
                border-radius: 12px;
                padding: 24px;
                text-align: center;
                transition: all 0.3s ease;
            }

            .metric-card:hover {
                transform: translateY(-4px);
                border-color: #333333;
                box-shadow: 0 8px 32px rgba(255,255,255,0.05);
            }

            .metric-value {
                font-size: 2.5rem;
                font-weight: 700;
                margin-bottom: 8px;
                display: block;
            }

            .metric-label {
                color: #aaaaaa;
                font-size: 0.9rem;
                text-transform: uppercase;
                letter-spacing: 0.5px;
            }

            .section-title {
                font-size: 2rem;
                font-weight: 700;
                margin-bottom: 24px;
                display: flex;
                align-items: center;
                gap: 12px;
            }

            .tickets-container {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(500px, 1fr));
                gap: 24px;
                margin-bottom: 40px;
            }

            .ticket-card {
                background: linear-gradient(135deg, #111111 0%, #1a1a1a 100%);
                border: 1px solid #222222;
                border-radius: 12px;
                padding: 28px;
                transition: all 0.3s ease;
                position: relative;
                overflow: hidden;
            }

            .ticket-card:hover {
                transform: translateY(-2px);
                border-color: #333333;
                box-shadow: 0 12px 48px rgba(255,255,255,0.08);
            }

            .ticket-card::before {
                content: '';
                position: absolute;
                top: 0;
                left: 0;
                right: 0;
                height: 3px;
            }

            .ticket-card.priority-critical::before { background: #dc2626; }
            .ticket-card.priority-high::before { background: #f59e0b; }
            .ticket-card.priority-medium::before { background: #3b82f6; }
            .ticket-card.priority-low::before { background: #10b981; }

            .ticket-header {
                display: flex;
                justify-content: space-between;
                align-items: flex-start;
                margin-bottom: 16px;
                gap: 16px;
            }

            .ticket-title {
                font-size: 1.25rem;
                font-weight: 600;
                line-height: 1.3;
                flex: 1;
            }

            .ticket-priority {
                padding: 6px 12px;
                border-radius: 24px;
                font-size: 0.75rem;
                font-weight: 600;
                text-transform: uppercase;
                letter-spacing: 0.5px;
                white-space: nowrap;
            }

            .priority-critical { background: #dc2626; color: #ffffff; }
            .priority-high { background: #f59e0b; color: #000000; }
            .priority-medium { background: #3b82f6; color: #ffffff; }
            .priority-low { background: #10b981; color: #ffffff; }

            .ticket-meta {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
                gap: 16px;
                margin-bottom: 20px;
            }

            .meta-item {
                display: flex;
                align-items: center;
                gap: 8px;
                color: #aaaaaa;
                font-size: 0.9rem;
            }

            .meta-item i {
                width: 16px;
                color: #666666;
            }

            .ticket-status {
                padding: 4px 10px;
                border-radius: 12px;
                font-size: 0.75rem;
                font-weight: 500;
            }

            .status-open { background: rgba(220, 38, 38, 0.2); color: #fca5a5; }
            .status-resolved { background: rgba(16, 185, 129, 0.2); color: #6ee7b7; }
            .status-in-progress { background: rgba(59, 130, 246, 0.2); color: #93c5fd; }
            .status-closed { background: rgba(107, 114, 128, 0.2); color: #d1d5db; }

            .ticket-description {
                color: #cccccc;
                margin-bottom: 16px;
                font-size: 0.95rem;
                line-height: 1.6;
            }

            .ticket-resolution {
                background: rgba(255, 255, 255, 0.03);
                border: 1px solid #222222;
                border-left: 3px solid #444444;
                padding: 16px;
                border-radius: 8px;
                font-size: 0.9rem;
                line-height: 1.5;
                color: #dddddd;
            }

            .ticket-tags {
                display: flex;
                flex-wrap: wrap;
                gap: 8px;
                margin-top: 16px;
            }

            .tag {
                background: rgba(255, 255, 255, 0.1);
                color: #cccccc;
                padding: 4px 8px;
                border-radius: 12px;
                font-size: 0.75rem;
                border: 1px solid #333333;
            }

            /* Chat Bot Styles */
            .chat-toggle {
                position: fixed;
                bottom: 32px;
                right: 32px;
                width: 64px;
                height: 64px;
                background: linear-gradient(135deg, #222222 0%, #333333 100%);
                border: 2px solid #444444;
                border-radius: 50%;
                display: flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                box-shadow: 0 8px 32px rgba(0, 0, 0, 0.4);
                transition: all 0.3s ease;
                z-index: 1000;
                color: #ffffff;
                font-size: 28px;
            }

            .chat-toggle:hover {
                transform: scale(1.1);
                background: linear-gradient(135deg, #333333 0%, #444444 100%);
                box-shadow: 0 12px 48px rgba(255, 255, 255, 0.1);
            }

            .chat-container {
                position: fixed;
                bottom: 110px;
                right: 32px;
                width: 420px;
                height: 560px;
                background: linear-gradient(135deg, #111111 0%, #1a1a1a 100%);
                border: 1px solid #333333;
                border-radius: 16px;
                box-shadow: 0 20px 80px rgba(0, 0, 0, 0.6);
                display: none;
                flex-direction: column;
                overflow: hidden;
                z-index: 999;
            }

            .chat-header {
                background: linear-gradient(135deg, #222222 0%, #333333 100%);
                padding: 20px;
                display: flex;
                justify-content: space-between;
                align-items: center;
                border-bottom: 1px solid #333333;
            }

            .chat-header h3 {
                margin: 0;
                font-size: 1.1rem;
                font-weight: 600;
            }

            .chat-close {
                background: none;
                border: none;
                color: #aaaaaa;
                font-size: 20px;
                cursor: pointer;
                padding: 4px;
                border-radius: 4px;
                transition: all 0.2s ease;
            }

            .chat-close:hover {
                background: rgba(255, 255, 255, 0.1);
                color: #ffffff;
            }

            .chat-messages {
                flex: 1;
                overflow-y: auto;
                padding: 20px;
                display: flex;
                flex-direction: column;
                gap: 16px;
            }

            .message {
                max-width: 85%;
                padding: 12px 16px;
                border-radius: 16px;
                font-size: 0.9rem;
                line-height: 1.4;
                word-wrap: break-word;
            }

            .user-message {
                align-self: flex-end;
                background: linear-gradient(135deg, #333333 0%, #444444 100%);
                color: #ffffff;
            }

            .bot-message {
                align-self: flex-start;
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid #222222;
                color: #eeeeee;
            }

            .chat-input {
                padding: 20px;
                display: flex;
                gap: 12px;
                border-top: 1px solid #333333;
            }

            .chat-input input {
                flex: 1;
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid #333333;
                border-radius: 24px;
                padding: 12px 16px;
                color: #ffffff;
                outline: none;
                font-size: 0.9rem;
            }

            .chat-input input::placeholder {
                color: #666666;
            }

            .chat-input input:focus {
                border-color: #555555;
                background: rgba(255, 255, 255, 0.08);
            }

            .chat-input button {
                background: linear-gradient(135deg, #333333 0%, #444444 100%);
                border: 1px solid #555555;
                color: #ffffff;
                padding: 12px 20px;
                border-radius: 24px;
                cursor: pointer;
                transition: all 0.3s ease;
                font-size: 0.9rem;
                font-weight: 500;
            }

            .chat-input button:hover {
                background: linear-gradient(135deg, #444444 0%, #555555 100%);
                transform: translateY(-1px);
            }

            .chat-input button:disabled {
                opacity: 0.5;
                cursor: not-allowed;
                transform: none;
            }

            .loading {
                text-align: center;
                padding: 40px;
                color: #666666;
                font-size: 1.1rem;
            }

            .loading i {
                animation: spin 1s linear infinite;
                margin-right: 12px;
            }

            @keyframes spin {
                from { transform: rotate(0deg); }
                to { transform: rotate(360deg); }
            }

            /* Responsive Design */
            @media (max-width: 1024px) {
                .tickets-container {
                    grid-template-columns: 1fr;
                }
                
                .chat-container {
                    width: calc(100vw - 24px);
                    right: 12px;
                    left: 12px;
                }
            }

            @media (max-width: 768px) {
                .header h1 {
                    font-size: 2.5rem;
                }
                
                .container {
                    padding: 16px;
                }
                
                .header {
                    padding: 32px 24px;
                }
                
                .metrics-grid {
                    grid-template-columns: repeat(2, 1fr);
                    gap: 16px;
                }
                
                .ticket-card {
                    padding: 20px;
                }
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1><i class="fas fa-ticket-alt"></i> KB Ticket Management</h1>
                <p class="subtitle">AI-powered Ticket dashboard</p>
            </div>

            <!-- Metrics Grid -->
            <div id="metricsGrid" class="metrics-grid">
                <div class="metric-card">
                    <span class="metric-value" id="totalTickets">-</span>
                    <span class="metric-label">Total Tickets</span>
                </div>
                <div class="metric-card">
                    <span class="metric-value" id="openTickets">-</span>
                    <span class="metric-label">Open</span>
                </div>
                <div class="metric-card">
                    <span class="metric-value" id="resolvedTickets">-</span>
                    <span class="metric-label">Resolved</span>
                </div>
                <div class="metric-card">
                    <span class="metric-value" id="avgResolution">-</span>
                    <span class="metric-label">Avg Resolution (hrs)</span>
                </div>
            </div>

            <!-- Tickets Section -->
            <h2 class="section-title">
                <i class="fas fa-clock"></i>
                Latest Tickets
            </h2>

            <div id="ticketsContainer" class="tickets-container">
                <div class="loading">
                    <i class="fas fa-spinner"></i> Loading production data...
                </div>
            </div>
        </div>

        <!-- Chat Toggle -->
        <button class="chat-toggle" onclick="toggleChat()">
            <i class="fas fa-robot"></i>
        </button>

        <!-- Chat Container -->
        <div class="chat-container" id="chatContainer">
            <div class="chat-header">
                <h3><i class="fas fa-brain"></i> AI Assistant</h3>
                <button class="chat-close" onclick="toggleChat()">
                    <i class="fas fa-times"></i>
                </button>
            </div>
            <div class="chat-messages" id="chatMessages">
                <div class="message bot-message">
                    🚀 <strong>Enterprise AI Assistant Online</strong><br><br>
                    I can help you with:<br>
                    • Real-time ticket analysis<br>
                    • System performance metrics<br>
                    • Priority recommendations<br>
                    • Operational insights<br><br>
                    How can I assist your operations today?
                </div>
            </div>
            <div class="chat-input">
                <input type="text" id="chatInput" placeholder="Ask about tickets, metrics, or system status..." maxlength="1000">
                <button id="chatSend" onclick="sendMessage()">
                    <i class="fas fa-paper-plane"></i>
                </button>
            </div>
        </div>

        <script>
            let chatOpen = false;
            let currentSessionId = null;

            // Initialize dashboard
            document.addEventListener('DOMContentLoaded', async () => {
                await loadMetrics();
                await loadTickets();
                
                // Auto-refresh every 30 seconds
                setInterval(async () => {
                    await loadMetrics();
                    await loadTickets();
                }, 30000);
            });

            async function loadMetrics() {
                try {
                    const response = await fetch('/api/metrics');
                    const result = await response.json();
                    
                    if (result.success) {
                        const data = result.data;
                        document.getElementById('totalTickets').textContent = data.total_tickets;
                        document.getElementById('openTickets').textContent = data.status_breakdown['Open'] || 0;
                        document.getElementById('resolvedTickets').textContent = data.status_breakdown['Resolved'] || 0;
                        document.getElementById('avgResolution').textContent = data.performance_metrics.avg_resolution_time_hours || '0';
                    }
                } catch (error) {
                    console.error('Error loading metrics:', error);
                }
            }

            async function loadTickets() {
                try {
                    const response = await fetch('/api/tickets?limit=6');
                    const result = await response.json();
                    
                    if (result.success && result.data.tickets) {
                        displayTickets(result.data.tickets);
                    }
                } catch (error) {
                    console.error('Error loading tickets:', error);
                    document.getElementById('ticketsContainer').innerHTML = `
                        <div class="loading" style="color: #dc2626;">
                            <i class="fas fa-exclamation-triangle"></i> Failed to load tickets
                        </div>
                    `;
                }
            }

            function displayTickets(tickets) {
                const container = document.getElementById('ticketsContainer');
                
                if (!tickets || tickets.length === 0) {
                    container.innerHTML = '<div class="loading">No tickets available</div>';
                    return;
                }

                container.innerHTML = tickets.map(ticket => `
                    <div class="ticket-card priority-${ticket.priority.toLowerCase()}">
                        <div class="ticket-header">
                            <h3 class="ticket-title">${ticket.ticket_name}</h3>
                            <span class="ticket-priority priority-${ticket.priority.toLowerCase()}">${ticket.priority}</span>
                        </div>
                        
                        <div class="ticket-meta">
                            <div class="meta-item">
                                <i class="fas fa-user"></i>
                                <span>${ticket.assignee}</span>
                            </div>
                            <div class="meta-item">
                                <i class="fas fa-calendar-alt"></i>
                                <span>${formatDateTime(ticket.created_at)}</span>
                            </div>
                            <div class="meta-item">
                                <i class="fas fa-tag"></i>
                                <span>${ticket.category}</span>
                            </div>
                            <div class="meta-item">
                                <i class="fas fa-info-circle"></i>
                                <span class="ticket-status status-${ticket.status.toLowerCase().replace(' ', '-')}">${ticket.status}</span>
                            </div>
                        </div>
                        
                        <div class="ticket-description">
                            ${ticket.description}
                        </div>
                        
                        ${ticket.resolution_help ? `
                            <div class="ticket-resolution">
                                <strong><i class="fas fa-tools"></i> Resolution Progress:</strong><br>
                                ${ticket.resolution_help}
                            </div>
                        ` : ''}
                        
                        ${ticket.tags && ticket.tags.length > 0 ? `
                            <div class="ticket-tags">
                                ${ticket.tags.map(tag => `<span class="tag">${tag}</span>`).join('')}
                            </div>
                        ` : ''}
                    </div>
                `).join('');
            }

            function formatDateTime(isoString) {
                if (!isoString) return 'N/A';
                try {
                    const date = new Date(isoString);
                    return date.toLocaleDateString() + ' ' + date.toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
                } catch {
                    return 'Invalid Date';
                }
            }

            // Chat functionality
            function toggleChat() {
                chatOpen = !chatOpen;
                const container = document.getElementById('chatContainer');
                container.style.display = chatOpen ? 'flex' : 'none';
                
                if (chatOpen && !currentSessionId) {
                    currentSessionId = generateSessionId();
                    document.getElementById('chatInput').focus();
                }
            }

            function generateSessionId() {
                return 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
            }

            async function sendMessage() {
                const input = document.getElementById('chatInput');
                const sendBtn = document.getElementById('chatSend');
                const message = input.value.trim();
                
                if (!message) return;
                
                addMessage(message, true);
                input.value = '';
                sendBtn.disabled = true;
                
                // Add thinking indicator
                const thinkingId = addThinkingMessage();
                
                try {
                    const response = await fetch('/api/chat/stream', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ 
                            message: message,
                            session_id: currentSessionId 
                        })
                    });
                    
                    if (!response.ok) {
                        throw new Error(`HTTP ${response.status}`);
                    }
                    
                    const reader = response.body.getReader();
                    const decoder = new TextDecoder();
                    
                    removeMessage(thinkingId);
                    let botMessageId = addMessage('', false);
                    let fullResponse = '';
                    
                    while (true) {
                        const { value, done } = await reader.read();
                        if (done) break;
                        
                        const chunk = decoder.decode(value);
                        const lines = chunk.split('\\n');
                        
                        for (const line of lines) {
                            if (line.startsWith('data: ')) {
                                try {
                                    const data = JSON.parse(line.slice(6));
                                    if (data.type === 'chunk' && data.content) {
                                        fullResponse += data.content;
                                        updateMessage(botMessageId, fullResponse);
                                    }
                                } catch (e) {
                                    console.debug('JSON parse error:', e);
                                }
                            }
                        }
                    }
                    
                } catch (error) {
                    removeMessage(thinkingId);
                    addMessage(`❌ Error: ${error.message}`, false);
                } finally {
                    sendBtn.disabled = false;
                }
            }

            function addMessage(content, isUser) {
                const messages = document.getElementById('chatMessages');
                const messageId = 'msg_' + Date.now() + '_' + Math.random().toString(36).substr(2, 5);
                const div = document.createElement('div');
                div.id = messageId;
                div.className = `message ${isUser ? 'user-message' : 'bot-message'}`;
                div.innerHTML = isUser ? content : (content || '');
                messages.appendChild(div);
                messages.scrollTop = messages.scrollHeight;
                return messageId;
            }

            function addThinkingMessage() {
                const messages = document.getElementById('chatMessages');
                const messageId = 'thinking_' + Date.now();
                const div = document.createElement('div');
                div.id = messageId;
                div.className = 'message bot-message';
                div.innerHTML = '<i class="fas fa-brain fa-pulse"></i> Analyzing...';
                messages.appendChild(div);
                messages.scrollTop = messages.scrollHeight;
                return messageId;
            }

            function updateMessage(messageId, content) {
                const element = document.getElementById(messageId);
                if (element) {
                    element.innerHTML = content;
                    const messages = document.getElementById('chatMessages');
                    messages.scrollTop = messages.scrollHeight;
                }
            }

            function removeMessage(messageId) {
                const element = document.getElementById(messageId);
                if (element) element.remove();
            }

            // Enter key support
            document.getElementById('chatInput').addEventListener('keypress', (e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    sendMessage();
                }
            });
        </script>
    </body>
    </html>
    """

# Error handlers
@app.exception_handler(404)
async def not_found_handler(request, exc):
    return APIResponse(
        success=False,
        message="Endpoint not found",
        data={"path": str(request.url.path)}
    )

@app.exception_handler(500)
async def server_error_handler(request, exc):
    logger.error(f"Server error: {str(exc)}")
    return APIResponse(
        success=False,
        message="Internal server error"
    )

if __name__ == "__main__":
    logger.info("Starting Enterprise Ticket Management System...")
    uvicorn.run(
        app, 
        host="127.0.0.1", 
        port=8000, 
        reload=True,
        log_level="info",
        access_log=True
    )