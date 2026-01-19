import uuid
import logging
from typing import Dict, Any, Optional
from models.schemas import AgentInfo, BaseAgentResponse

class AgentBase:
    """
    Base class for all agents to provide versioning and standardized responses.
    """
    def __init__(self, name: str, version: str):
        self.name = name
        self.version = version
        self.logger = logging.getLogger(name)

    def create_response(self, 
                       data: Dict[str, Any], 
                       correlation_id: Optional[str] = None,
                       status: str = "success", 
                       error: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        
        agent_info = AgentInfo(
            agent_name=self.name,
            agent_version=self.version,
            correlation_id=correlation_id or str(uuid.uuid4())
        )
        
        response = {
            "agent_info": agent_info.model_dump(),
            "status": status,
            "data": data
        }
        
        if error:
            response["error"] = error
            
        return response

    def log_error(self, message: str, error: Exception, correlation_id: Optional[str] = None):
        self.logger.error(f"[{correlation_id}] {message}: {str(error)}", exc_info=True)
