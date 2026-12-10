from sqlalchemy import select

from .models import OrderMessage


def message_data(message):
    return {
        "id": message.id,
        "sender_role": message.sender_role,
        "body": message.body,
        "created_at": message.created_at.isoformat() + "Z",
    }


def messages_for(db, order_id):
    query = select(OrderMessage).where(OrderMessage.order_id == order_id).order_by(OrderMessage.id)
    return [message_data(message) for message in db.scalars(query)]


def add_message(db, order_id, sender_role, body):
    message = OrderMessage(order_id=order_id, sender_role=sender_role, body=body)
    db.add(message)
    db.commit()
    return message_data(message)

