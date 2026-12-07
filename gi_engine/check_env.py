"""Print whether the API key is set. Never prints the key."""

from gi_engine.env import key_status

if __name__ == "__main__":
    print(key_status())
