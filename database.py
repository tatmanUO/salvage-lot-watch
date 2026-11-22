import os
from pymongo import MongoClient


def connect():
    client = MongoClient(os.getenv('MONGO_URI', 'mongodb://localhost:27017/copart'), serverSelectionTimeoutMS=3000,waitQueueTimeoutMS=5000,maxPoolSize=int(os.getenv('MONGO_POOL_SIZE','40')),maxIdleTimeMS=60000,tz_aware=True)
    return client, client.get_default_database().lots


def account_database(client):
    return client[os.getenv("ACCOUNT_DB", client.get_default_database().name + "_accounts")]
