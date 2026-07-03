"""LLM local (Qwen2.5-Instruct) : invente un concept de monstre UNIQUE.

Remplace les listes de sujets pré-faites par une génération à la volée, guidée
par la difficulté + un thème aléatoire, pour une vraie variété sans répétition.
"""
from __future__ import annotations

import random
import re

from ..config import Config

_MODEL = None
_TOK = None

_SYSTEM = (
    "You design monsters for a CREEPY, GORY horror game, inspired by SIREN HEAD "
    "and analog horror: tall, eerie, deeply unsettling humanoid figures with a "
    "WRONG head (a rusted loudspeaker or siren, a featureless blank head, a cloth "
    "bag, a cracked porcelain mask, eyeless, too many eyes, or a gaping bloody "
    "maw). "
    "Invent ONE unique creature. CRITICAL SHAPE RULES (a 3D model is built from "
    "this, so the body must read clearly): a single UPRIGHT BIPEDAL HUMANOID — "
    "ONE head, TWO arms, TWO legs, standing straight, arms held AWAY from the "
    "body, legs apart. It walks on TWO LEGS. "
    "Keep the silhouette SOLID, BOLD and SMOOTH: a THICK, HEAVY, FLESHY body "
    "with lots of meat and CHUNKY limbs. "
    "STRICTLY FORBIDDEN: skeletal, skeleton, bony, thin, skinny, gaunt, emaciated, "
    "spindly limbs; shadow, mist, fog, smoke, darkness; machinery, metal, blades, "
    "spikes, antennae, needles, rods, wires; four legs, crawling, ball shape, "
    "tentacle mass, vehicles. "
    "Make it DEEPLY CREEPY and GORY through the SKIN: pale bloated rotting flesh, "
    "blood, open wounds, stitched or peeled skin, sickly grey tones — gore lives "
    "on the surface, the body stays thick and simple. "
    "Not a name, not a place. A single SHORT noun phrase, max 12 words, no "
    "preamble, no quotes. "
    "Example: gaunt figure with a rusted loudspeaker head, pale blood-streaked body."
)


def _load():
    global _MODEL, _TOK
    if _MODEL is not None:
        return _MODEL, _TOK
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    cfg = Config.load()
    mid = cfg.get("llm.model_id", "Qwen/Qwen2.5-1.5B-Instruct")
    _TOK = AutoTokenizer.from_pretrained(mid)
    _MODEL = AutoModelForCausalLM.from_pretrained(mid, torch_dtype=torch.float16)
    _MODEL.to("cuda")
    _MODEL.eval()
    return _MODEL, _TOK


def free_vram() -> None:
    global _MODEL, _TOK
    import gc

    import torch

    _MODEL = None
    _TOK = None
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def _clean(text: str) -> str:
    text = text.strip().splitlines()[0] if text.strip() else text
    text = text.strip().strip('"').strip("'").strip()
    text = re.sub(r"^(a |an |the )", "", text, flags=re.IGNORECASE)
    # Plafonne à 14 mots : le template structurel (pose + corps plein + fond)
    # est prioritaire dans les 77 tokens CLIP ; un sujet court évite de le tronquer.
    words = text.split()
    if len(words) > 14:
        text = " ".join(words[:14])
    return text.rstrip(".,;:")


_ITEM_SYSTEM = {
    "deco": (
        "You design creepy DECORATION props for a horror farm game (skulls, "
        "candelabras, cursed furniture, bones, jars, idols). Invent ONE unique, "
        "disturbing decorative OBJECT (not a creature, not a person). Describe its "
        "physical appearance only as a short noun phrase, max 16 words, vivid grim "
        "detail, no preamble, no quotes."
    ),
    "weapon": (
        "You design HAND-HELD WEAPONS for a horror shooter (guns, rifles, cursed "
        "firearms, energy weapons, bone guns). Invent ONE unique weapon OBJECT "
        "the player holds (not a creature, not a turret). Describe its physical "
        "appearance only as a short noun phrase, max 16 words, no preamble, no quotes."
    ),
}


def generate_item_subject(item_type: str, cfg: Config) -> str:
    """Invente un concept d'objet unique (deco ou turret) via le LLM."""
    import torch

    model, tok = _load()
    system = _ITEM_SYSTEM.get(item_type, _ITEM_SYSTEM["deco"])
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": "Invent one now."},
    ]
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tok(text, return_tensors="pt").to(model.device)
    with torch.no_grad():
        out = model.generate(
            **inputs, max_new_tokens=32, do_sample=True,
            temperature=float(cfg.get("llm.temperature", 1.1)), top_p=0.95,
        )
    resp = tok.decode(out[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
    # Plafonne à 16 mots
    words = _clean(resp).split()
    return " ".join(words[:16])


def generate_subject(difficulty: str, cfg: Config) -> str:
    """Renvoie une description de créature unique pour la difficulté donnée."""
    import torch

    model, tok = _load()
    intensity = cfg.get(f"llm.intensity.{difficulty}", "")
    themes = cfg.get("llm.themes", [])
    theme = random.choice(themes) if themes else ""
    user = (
        f"Difficulty: {difficulty}. {intensity} "
        f"Draw loose inspiration from: {theme}. Invent one now."
    )
    messages = [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": user},
    ]
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tok(text, return_tensors="pt").to(model.device)
    with torch.no_grad():
        out = model.generate(
            **inputs,
            max_new_tokens=int(cfg.get("llm.max_new_tokens", 40)),
            do_sample=True,
            temperature=float(cfg.get("llm.temperature", 1.1)),
            top_p=0.95,
        )
    resp = tok.decode(out[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
    return _clean(resp)
