from models import User


def greeting(user: User) -> str:
    return "Hello " + user.name + ", you are " + user.age + " years old"


def signature(user: User) -> str:
    return f"{user.name} <{user.email}>"
