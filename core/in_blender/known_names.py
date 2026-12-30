"""How engines name pictures, materials and models of the same thing. Used inside and outside of Blender."""
import re

BASE = {"basecolor", "basecolour", "albedo", "diffuse", "diff", "color", "colour", "col", "basemap", "maintex"}
FRONT = {"t", "tex", "m", "mat", "mi", "sm", "sk", "s"}  # the short words engines put in front of names


def plain(name):
    """What a picture, a material and a model of the same thing have in common: T_Oak_BaseColor and M_Oak are both "oak". Second: is it the picture of the colours?"""
    w = [x for x in re.split(r"[^a-z0-9]+", re.sub(r"(?i)base[ _-]?colou?r", "basecolor", name).lower()) if x]
    colours = len(w) > 1 and w[-1] in BASE
    w = w[:-1] if colours else w
    return "-".join(w[1:] if len(w) > 1 and w[0] in FRONT else w), colours


def keys(material, model=""):
    """Plain names to look for, the best first. A prefix of the project in front (Game_Env_Anvil) may be missing on the picture."""
    out = []
    for n in (material, model):
        w = plain(re.sub(r"\.\d+$", "", n))[0].split("-") if n else []
        out += ["-".join(w[i:]) for i in range(len(w)) if len("-".join(w[i:])) > 2 and (i == 0 or n == model)]
    return list(dict.fromkeys(out))
