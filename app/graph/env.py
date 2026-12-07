import os
from dotenv import load_dotenv, find_dotenv
import boto3

env_path = find_dotenv()
if not env_path:
    raise FileNotFoundError(".env file not found.")
load_dotenv(env_path)

model_name = os.getenv("MODEL_NAME")

def get_env_variable(var_name: str) -> str:
    value = os.getenv(var_name)
    if value is None:
        raise ValueError(f"{var_name} not found in .env file.")
    return value

def get_bedrock_client():
    bedrock_client = boto3.client(
    service_name='bedrock-runtime',
    region_name='us-east-1',
    aws_access_key_id=get_env_variable('AWS_ACCESS_KEY_ID'),
    aws_secret_access_key=get_env_variable('AWS_SECRET_ACCESS_KEY')
    )
    return bedrock_client

