
import logging 
import os 
import dotenv 

dotenv.load_dotenv()

logging.basicConfig(level=logging.ERROR)
from processing.move_to_vdb import run


if __name__ == "__main__":
    run( how_many= 100000000)

#16:41: 0
