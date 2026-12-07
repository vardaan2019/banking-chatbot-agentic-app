
from langchain_core.messages.tool import ToolMessage
from langchain_core.messages import AIMessage
from langgraph.prebuilt import ToolNode
from app.graph.state import BankingState
from langgraph.graph import StateGraph, START, END
from langgraph.types import RetryPolicy
from langchain.tools import tool
from app.graph.data import accounts_data
from app.graph.env import get_env_variable, get_bedrock_client
from langchain_aws.chat_models import ChatBedrock
import boto3
from langchain.agents import create_agent

@tool
def get_account_details(customer_id: int) -> str:
    """Finds the account details by customer_id"""
    print("get_account_details() called")
    account = next((acc for acc in accounts_data if acc["customer_id"] == customer_id), None)
    if account:
        return f"customer_id: {account['customer_id']}, balance: {account['balance']}"
    return "Account not found"

ALL_TOOLS = [get_account_details]



model = ChatBedrock(model_id=get_env_variable('MODEL_NAME'), client=get_bedrock_client())
model_with_tools = model.bind_tools(ALL_TOOLS)
account_graph = None

agent = create_agent(
    model=model,
    tools=ALL_TOOLS,
    system_prompt="You are a helpful assistant. Please suggest get_account_details tool in case asked about account details. However, if you know the answer then don't suggest any tool to be called."
)

def account_operations_node(state: BankingState) -> dict:
    """"Performs all account related operations like giving account details, balance enquiry etc."""
    #response = model_with_tools.invoke(state["messages"])
    response = agent.invoke(
        {
            "messages": state["messages"]
        }
    )
    return {"messages": [response], "execution_status": "COMPLETED"}

def route_after_account_node(state: BankingState) -> str:
    """Route to tools only when model produces tool calls"""
    last_message = state['messages'][-1]
    if getattr(last_message, "tool_calls", None):
        return "tools"
    return END

def build_accounts_graph():
    account_graph_builder = StateGraph(BankingState)
    account_graph_builder.add_node("account_operations", account_operations_node)
    account_graph_builder.add_node("route_after_account", route_after_account_node)
    account_graph_builder.add_node("tools", ToolNode(ALL_TOOLS))
    
    account_graph_builder.add_edge(START, "account_operations")
    account_graph_builder.add_conditional_edges(
        "account_operations",
        route_after_account_node,
        {
            "tools": "tools",
            END: END
        }
    )
    account_graph_builder.add_edge("tools", "account_operations")
    
    global account_graph
    account_graph = account_graph_builder.compile()
    return account_graph

