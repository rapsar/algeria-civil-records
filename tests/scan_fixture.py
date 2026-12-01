"""Deterministic page-like texture for acquisition integration tests."""
import random
from PIL import Image,ImageDraw


def scan_image(size,seed=0):
    image=Image.new('RGB',size,(220,220,220));draw=ImageDraw.Draw(image);rng=random.Random(seed)
    for y in range(50,size[1]-50,40):
        for x in range(50,size[0]-100,100):
            draw.rectangle((x,y,x+rng.randint(20,80),y+8),fill=(40,40,40))
    return image
