from greet import signature
from models import User

if __name__ == "__main__":
    print(signature(User("Ana", 30, "ana@example.com")))
