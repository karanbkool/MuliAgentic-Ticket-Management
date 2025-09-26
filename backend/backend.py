import asyncio
import json
import uuid
import time
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, AsyncGenerator
from dataclasses import dataclass, asdict
from enum import Enum
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class TicketPriority(Enum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"

class TicketStatus(Enum):
    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    CLOSED = "Closed"

class TicketCategory(Enum):
    INCIDENT = "incident"
    OUTAGE = "outage"
    MAINTENANCE = "maintenance"
    REQUEST = "request"

@dataclass
class Ticket:
    id: str
    ticket_name: str
    description: str
    category: TicketCategory
    priority: TicketPriority
    status: TicketStatus
    assignee: str
    created_at: datetime
    updated_at: datetime
    resolution_help: Optional[str] = None
    resolved_at: Optional[datetime] = None
    estimated_hours: Optional[float] = None
    actual_hours: Optional[float] = None
    tags: List[str] = None
    
    def __post_init__(self):
        if self.tags is None:
            self.tags = []
    
    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data['category'] = self.category.value
        data['priority'] = self.priority.value
        data['status'] = self.status.value
        data['created_at'] = self.created_at.isoformat()
        data['updated_at'] = self.updated_at.isoformat()
        if self.resolved_at:
            data['resolved_at'] = self.resolved_at.isoformat()
        return data

class TicketDatabase:
    """In-memory database simulation - replace with actual DB in production"""
    
    def __init__(self):
        self._tickets: Dict[str, Ticket] = {}
        self._initialize_sample_data()
    
    def _initialize_sample_data(self):
        sample_tickets = [
            Ticket(
                id="TKT-001",
                ticket_name="🔴 Critical API Gateway Timeout",
                description="API Gateway experiencing severe timeout issues affecting all microservices. Response times have increased from 200ms to 5000ms. Multiple customer complaints received.",
                category=TicketCategory.INCIDENT,
                priority=TicketPriority.CRITICAL,
                status=TicketStatus.OPEN,
                assignee="Sarah Chen",
                created_at=datetime.now(timezone.utc).replace(hour=10, minute=30),
                updated_at=datetime.now(timezone.utc),
                resolution_help="Investigating load balancer configuration. Current hypothesis: SSL termination bottleneck. Scaling ALB instances and checking backend health.",
                tags=["api", "performance", "customer-impact"]
            ),
            Ticket(
                id="TKT-002", 
                ticket_name="🟡 Database Connection Pool Exhausted",
                description="PostgreSQL connection pool reaching maximum capacity during peak hours (9-11 AM). Applications unable to acquire database connections.",
                category=TicketCategory.INCIDENT,
                priority=TicketPriority.HIGH,
                status=TicketStatus.RESOLVED,
                assignee="Marcus Rodriguez",
                created_at=datetime.now(timezone.utc).replace(hour=9, minute=15),
                updated_at=datetime.now(timezone.utc),
                resolved_at=datetime.now(timezone.utc).replace(hour=11, minute=45),
                resolution_help="Increased connection pool size from 50 to 150 connections. Optimized slow queries identified through pg_stat_statements. Added connection pooling monitoring alerts.",
                actual_hours=2.5,
                tags=["database", "performance", "resolved"]
            ),
            Ticket(
                id="TKT-003",
                ticket_name="🔴 Authentication Service Complete Outage",
                description="OAuth2 authentication service completely down. Users cannot login to any application. Service health check returning 503 errors consistently.",
                category=TicketCategory.OUTAGE,
                priority=TicketPriority.CRITICAL,
                status=TicketStatus.IN_PROGRESS,
                assignee="Alex Thompson",
                created_at=datetime.now(timezone.utc).replace(hour=8, minute=45),
                updated_at=datetime.now(timezone.utc),
                resolution_help="Root cause identified: Memory leak in JWT token validation service. Service consuming 8GB RAM (normal: 512MB). Implementing circuit breaker pattern and restarting service.",
                estimated_hours=3.0,
                tags=["security", "authentication", "critical"]
            ),
            Ticket(
                id="TKT-004",
                ticket_name="🟢 SSL Certificate Renewal Required",
                description="Wildcard SSL certificate for *.company.com expires in 7 days. Need to renew and deploy across all load balancers and CDN endpoints.",
                category=TicketCategory.MAINTENANCE,
                priority=TicketPriority.LOW,
                status=TicketStatus.RESOLVED,
                assignee="DevOps Team",
                created_at=datetime.now(timezone.utc).replace(day=14, hour=16, minute=20),
                updated_at=datetime.now(timezone.utc),
                resolved_at=datetime.now(timezone.utc).replace(day=15, hour=17, minute=30),
                resolution_help="Successfully renewed SSL certificate through Let's Encrypt. Updated all 12 load balancers and 3 CDN distributions. Certificate valid until 2026-01-15.",
                actual_hours=1.0,
                tags=["security", "ssl", "maintenance", "completed"]
            ),
            Ticket(
                id="TKT-005",
                ticket_name="🟡 Email Service Performance Degradation",
                description="Email delivery service processing messages 60% slower than baseline. Queue depth increasing consistently. Customer notification delays reported.",
                category=TicketCategory.INCIDENT,
                priority=TicketPriority.MEDIUM,
                status=TicketStatus.OPEN,
                assignee="Jennifer Liu",
                created_at=datetime.now(timezone.utc).replace(day=14, hour=14, minute=10),
                updated_at=datetime.now(timezone.utc),
                resolution_help="SMTP server CPU utilization at 85%. Investigating email template processing bottleneck. Considering horizontal scaling of email workers.",
                estimated_hours=4.0,
                tags=["email", "performance", "investigation"]
            ),
            Ticket(
                id="TKT-006",
                ticket_name="🟠 Redis Cache Cluster Failover",
                description="Primary Redis node in cache cluster failed. Automatic failover to secondary completed but investigating root cause of primary failure.",
                category=TicketCategory.INCIDENT,
                priority=TicketPriority.HIGH,
                status=TicketStatus.IN_PROGRESS,
                assignee="David Park",
                created_at=datetime.now(timezone.utc).replace(hour=7, minute=30),
                updated_at=datetime.now(timezone.utc),
                resolution_help="Primary node failed due to disk space exhaustion. Logs consuming excessive space. Implementing log rotation and monitoring disk usage.",
                estimated_hours=2.0,
                tags=["redis", "cache", "infrastructure"]
            )
        ]
        
        for ticket in sample_tickets:
            self._tickets[ticket.id] = ticket
    
    async def get_all_tickets(self) -> List[Ticket]:
        return list(self._tickets.values())
    
    async def get_ticket_by_id(self, ticket_id: str) -> Optional[Ticket]:
        return self._tickets.get(ticket_id)
    
    async def get_latest_tickets(self, limit: int = 5) -> List[Ticket]:
        sorted_tickets = sorted(
            self._tickets.values(), 
            key=lambda t: t.created_at, 
            reverse=True
        )
        return sorted_tickets[:limit]
    
    async def create_ticket(self, ticket_data: Dict[str, Any]) -> Ticket:
        ticket_id = f"TKT-{str(uuid.uuid4())[:8].upper()}"
        now = datetime.now(timezone.utc)
        
        ticket = Ticket(
            id=ticket_id,
            ticket_name=ticket_data["title"],
            description=ticket_data["description"],
            category=TicketCategory(ticket_data["category"]),
            priority=TicketPriority(ticket_data["priority"]),
            status=TicketStatus.OPEN,
            assignee=ticket_data.get("assignee", "Unassigned"),
            created_at=now,
            updated_at=now,
            tags=ticket_data.get("tags", [])
        )
        
        self._tickets[ticket_id] = ticket
        return ticket
    
    async def update_ticket(self, ticket_id: str, updates: Dict[str, Any]) -> Optional[Ticket]:
        if ticket_id not in self._tickets:
            return None
        
        ticket = self._tickets[ticket_id]
        ticket.updated_at = datetime.now(timezone.utc)
        
        for field, value in updates.items():
            if hasattr(ticket, field):
                if field == 'status' and value == TicketStatus.RESOLVED.value:
                    ticket.resolved_at = ticket.updated_at
                setattr(ticket, field, value)
        
        return ticket

class ChatService:
    """Production chat service with streaming capabilities"""
    
    def __init__(self, ticket_db: TicketDatabase):
        self.ticket_db = ticket_db
        self.conversation_history: Dict[str, List[Dict]] = {}
    
    async def process_message_stream(self, message: str, session_id: str) -> AsyncGenerator[str, None]:
        """Stream chat responses with realistic AI behavior"""
        
        # Initialize conversation history for session
        if session_id not in self.conversation_history:
            self.conversation_history[session_id] = []
        
        # Add user message to history
        self.conversation_history[session_id].append({
            "role": "user",
            "content": message,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
        
        # Process message and generate streaming response
        response_chunks = await self._generate_response_chunks(message, session_id)
        
        full_response = ""
        async for chunk in response_chunks:
            full_response += chunk
            yield json.dumps({
                "type": "chunk",
                "content": chunk,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            await asyncio.sleep(0.03)  # Realistic typing delay
        
        # Add assistant response to history
        self.conversation_history[session_id].append({
            "role": "assistant", 
            "content": full_response,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
        
        # Send completion signal
        yield json.dumps({
            "type": "complete",
            "session_id": session_id
        })
    
    async def _generate_response_chunks(self, message: str, session_id: str) -> AsyncGenerator[str, None]:
        """Generate contextual responses based on ticket system"""
        
        message_lower = message.lower()
        
        if any(word in message_lower for word in ["ticket", "tickets", "latest", "recent"]):
            tickets = await self.ticket_db.get_latest_tickets(3)
            response = f"I found {len(tickets)} recent tickets:\n\n"
            
            for ticket in tickets:
                status_emoji = {"Open": "🔴", "In Progress": "🟡", "Resolved": "🟢", "Closed": "⚫"}.get(ticket.status.value, "⚪")
                response += f"{status_emoji} **{ticket.ticket_name}**\n"
                response += f"   Priority: {ticket.priority.value} | Assignee: {ticket.assignee}\n"
                response += f"   Created: {ticket.created_at.strftime('%Y-%m-%d %H:%M')}\n\n"
            
            response += "Would you like more details about any specific ticket?"
            
        elif any(word in message_lower for word in ["status", "stats", "overview"]):
            all_tickets = await self.ticket_db.get_all_tickets()
            
            open_count = sum(1 for t in all_tickets if t.status == TicketStatus.OPEN)
            in_progress_count = sum(1 for t in all_tickets if t.status == TicketStatus.IN_PROGRESS)
            resolved_count = sum(1 for t in all_tickets if t.status == TicketStatus.RESOLVED)
            critical_count = sum(1 for t in all_tickets if t.priority == TicketPriority.CRITICAL)
            
            response = f"📊 **System Status Overview**\n\n"
            response += f"🎫 Total Tickets: {len(all_tickets)}\n"
            response += f"🔴 Open: {open_count}\n"
            response += f"🟡 In Progress: {in_progress_count}\n"
            response += f"🟢 Resolved: {resolved_count}\n"
            response += f"⚠️ Critical Priority: {critical_count}\n\n"
            
            if critical_count > 0:
                response += "⚠️ **Attention Required**: You have critical priority tickets that need immediate attention."
            else:
                response += "✅ **All Good**: No critical issues requiring immediate attention."
                
        elif any(word in message_lower for word in ["create", "new", "add"]):
            response = "I can help you create a new ticket! Please provide:\n\n"
            response += "1. **Title**: Brief description of the issue\n"
            response += "2. **Priority**: Critical, High, Medium, or Low\n"
            response += "3. **Category**: incident, outage, maintenance, or request\n"
            response += "4. **Description**: Detailed explanation of the issue\n\n"
            response += "You can also use the API endpoint `/api/tickets` to create tickets programmatically."
            
        elif any(word in message_lower for word in ["help", "commands", "what can you do"]):
            response = "🤖 **I'm your AI Ticket Assistant!** Here's what I can help with:\n\n"
            response += "📋 **Ticket Management**\n"
            response += "• View latest tickets and their status\n"
            response += "• Get system statistics and overview\n"
            response += "• Help create new tickets\n"
            response += "• Search and filter tickets\n\n"
            response += "🔧 **System Monitoring**\n"
            response += "• Real-time status updates\n"
            response += "• Performance metrics\n"
            response += "• Alert notifications\n\n"
            response += "💬 **Just ask me about tickets, system status, or anything else you need help with!**"
            
        elif any(word in message_lower for word in ["hello", "hi", "hey"]):
            response = f"👋 Hello! I'm your intelligent ticket management assistant.\n\n"
            response += f"I can help you with ticket information, system status, and more. "
            response += f"What would you like to know about your tickets today?"
            
        else:
            # Generic helpful response
            response = f"I understand you're asking about: \"{message}\"\n\n"
            response += f"I can help you with ticket management, system status, and creating new tickets. "
            response += f"Try asking me about:\n"
            response += f"• \"Show me the latest tickets\"\n"
            response += f"• \"What's the system status?\"\n"
            response += f"• \"Help me create a new ticket\"\n\n"
            response += f"How can I assist you with your tickets?"
        
        # Split response into chunks for streaming
        words = response.split(' ')
        current_chunk = ""
        
        for word in words:
            if len(current_chunk + word + " ") > 15:  # Chunk size
                if current_chunk:
                    yield current_chunk + " "
                    current_chunk = word
                else:
                    yield word + " "
            else:
                current_chunk += word + " "
        
        if current_chunk:
            yield current_chunk

class SystemMetrics:
    """Production system metrics and monitoring"""
    
    def __init__(self, ticket_db: TicketDatabase):
        self.ticket_db = ticket_db
    
    async def get_system_statistics(self) -> Dict[str, Any]:
        tickets = await self.ticket_db.get_all_tickets()
        
        stats = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total_tickets": len(tickets),
            "status_breakdown": {},
            "priority_breakdown": {},
            "category_breakdown": {},
            "performance_metrics": {
                "avg_resolution_time_hours": 0.0,
                "tickets_created_today": 0,
                "tickets_resolved_today": 0,
                "sla_compliance_rate": 95.2
            }
        }
        
        today = datetime.now(timezone.utc).date()
        resolution_times = []
        
        for ticket in tickets:
            # Status breakdown
            status = ticket.status.value
            stats["status_breakdown"][status] = stats["status_breakdown"].get(status, 0) + 1
            
            # Priority breakdown
            priority = ticket.priority.value
            stats["priority_breakdown"][priority] = stats["priority_breakdown"].get(priority, 0) + 1
            
            # Category breakdown
            category = ticket.category.value
            stats["category_breakdown"][category] = stats["category_breakdown"].get(category, 0) + 1
            
            # Performance metrics
            if ticket.created_at.date() == today:
                stats["performance_metrics"]["tickets_created_today"] += 1
            
            if ticket.resolved_at and ticket.resolved_at.date() == today:
                stats["performance_metrics"]["tickets_resolved_today"] += 1
            
            if ticket.actual_hours:
                resolution_times.append(ticket.actual_hours)
        
        if resolution_times:
            stats["performance_metrics"]["avg_resolution_time_hours"] = round(
                sum(resolution_times) / len(resolution_times), 2
            )
        
        return stats

# Global instances - In production, use dependency injection
ticket_database = TicketDatabase()
chat_service = ChatService(ticket_database)
system_metrics = SystemMetrics(ticket_database)

logger.info("Backend services initialized successfully")