from pymongo import AsyncMongoClient

from config import MONGO_URI

client = AsyncMongoClient(MONGO_URI)
db = client["murojaat_bot"]

users = db["users"]
messages = db["messages"]


async def get_user(user_id: int):
    return await users.find_one({"_id": user_id})


async def add_user(user_id: int, name: str, phone: str, username: str | None):
    await users.update_one(
        {"_id": user_id},
        {
            "$set": {
                "name": name,
                "phone": phone,
                "username": username,
            }
        },
        upsert=True,
    )


async def get_all_users():
    return await users.find().to_list(length=None)


async def save_message(admin_msg_id: int, user_id: int):
    await messages.insert_one({
        "_id": admin_msg_id,
        "user_id": user_id,
    })


async def get_message_owner(admin_msg_id: int):
    message = await messages.find_one({"_id": admin_msg_id})
    if message:
        return message["user_id"]
    return None