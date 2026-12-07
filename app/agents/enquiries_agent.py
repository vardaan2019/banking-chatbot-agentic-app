
from langchain_core.messages.tool import ToolMessage
from langchain_core.messages import AIMessage
from langgraph.prebuilt import ToolNode
from app.graph.state import BankingState
from langgraph.graph import StateGraph, START, END
from langgraph.types import RetryPolicy
from langchain.tools import tool
from langchain_ollama import ChatOllama
import os
import json
from dotenv import load_dotenv, find_dotenv
from langchain_community.document_loaders import TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings, ChatOllama
from langchain_community.vectorstores import FAISS
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableParallel, RunnablePassthrough, RunnableLambda
from langchain_core.output_parsers import StrOutputParser
from app.graph.env import get_env_variable
import boto3

enquiry_graph = None


# ---------- CONFIGURATION ----------
AWS_REGION = get_env_variable('AWS_REGION')  # Change to your Bedrock region
KNOWLEDGE_BASE_ID = get_env_variable('KNOWLEDGE_BASE_ID')  # Replace with your Knowledge Base ID
MODEL_ID = ChatOllama(model=get_env_variable('MODEL_NAME'))  # Example Bedrock model
MAX_TOKENS = 512
TEMPERATURE = 0.5
aws_access_key = get_env_variable('AWS_ACCESS_KEY_ID')
aws_secret_access_key = get_env_variable('AWS_SECRET_ACCESS_KEY')

# ---------- INITIALIZE CLIENTS ----------
try:
    bedrock_agent_client = boto3.client("bedrock-agent-runtime", region_name=AWS_REGION,
                                        aws_access_key_id=aws_access_key,
                                            aws_secret_access_key=aws_secret_access_key)
    bedrock_runtime_client = boto3.client("bedrock-runtime", region_name=AWS_REGION,
                                          aws_access_key_id=aws_access_key,
                                              aws_secret_access_key=aws_secret_access_key)
except Exception as e:
    print(f"Error initializing AWS clients: {e}")



def retrieve_documents_node(state: BankingState):

    """
    Retrieves relevant documents from AWS Bedrock Knowledge Base.
    """
    try:
        query_text = state['messages'][-1].content
        response = bedrock_agent_client.retrieve(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            retrievalQuery={"text": query_text}
        )
        documents = response.get("retrievalResults", [])
        return {
            "documents": documents
        }
    except Exception as e:
        print(f"Error retrieving from Knowledge Base: {e}")
        return {
            "documents": []
        }

def generate_answer_node(state: BankingState):
    """
    Sends context + user query to Bedrock model for generation.
    """

    user_query = state['messages'][-1].content
    documents = state['documents']
    context_text = "\n\n".join(
        document.page_content for document in documents
    )
    

    prompt = (
        f"Use the following pieces of the context to answer user's question.\n"
        f"If you don't know the answer, just say you don't know, don't try to make up the answer.\n"
        f"------------------------"
        f"Context:\n{context_text}\n\n"
        f"Question:\n{user_query}\n\n"
        f"Answer:"
    )


    try:
        body = {
        "messages": [
        {
            "role": "user",
            "content": [
                {
                    "text": prompt
                }
            ]
        }
        ],
        "inferenceConfig": {
            "maxTokens": 1000,
            "temperature": 0.7,
            "topP": 0.9
        }
        }

        response = bedrock_runtime_client.invoke_model(
            modelId=MODEL_ID,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json"
        )
        result = json.loads(response["body"].read())
        # Extract generated text
        generated_text = result["output"]["message"]["content"][0]["text"]

        return {"messages": [generated_text], "execution_status": "COMPLETED"}
    
    except Exception as e:
        print(f"Error generating answer: {e}")
        return {"execution_status": "ERROR"}



def build_enquires_graph():
    # Pre-RAG activity

    enquiry_graph_builder = StateGraph(BankingState)

    # Node registration
    enquiry_graph_builder.add_node("retrieve_documents_node", retrieve_documents_node)
    enquiry_graph_builder.add_node("generate_answer_node", generate_answer_node)

    # Add edges to nodes
    enquiry_graph_builder.add_edge(START, "retrieve_documents_node")
    enquiry_graph_builder.add_edge("retrieve_documents_node", "generate_answer_node")
    enquiry_graph_builder.add_edge("generate_answer_node", END)

    global enquiry_graph
    enquiry_graph = enquiry_graph_builder.compile()
    return enquiry_graph

