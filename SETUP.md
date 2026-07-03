# SETUP — installation complète (une fois par machine)

Matériel : GPU NVIDIA ≥ 10 Go de VRAM (validé sur RTX 3080 10 Go), ~40 Go de
disque (modèles compris), Windows.

## 1. Venv principal (SDXL, Hunyuan3D, rembg…)

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Le script installe Python 3.10 venv (`.venv`), PyTorch CUDA 12.1 et
`requirements.txt`. Vérifier ensuite :

```powershell
.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available())"  # True
```

## 2. Dépôts externes (dans `third_party/`)

```powershell
git clone https://github.com/Tencent-Hunyuan/Hunyuan3D-2 third_party/Hunyuan3D-2
git clone https://github.com/huanngzh/MV-Adapter third_party/MV-Adapter
git clone https://github.com/VAST-AI-Research/UniRig third_party/UniRig
```

## 3. Venv du rig (UniRig veut Python 3.11)

```powershell
py -3.11 -m venv .venv-rig
.venv-rig\Scripts\python.exe -m pip install --upgrade pip
.venv-rig\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cu121
.venv-rig\Scripts\python.exe -m pip install -r third_party/UniRig/requirements.txt
```

## 4. Blender

Installer Blender (4.x ou 5.x) : https://www.blender.org/download/
Le chemin attendu par le README : `C:\Program Files\Blender Foundation\Blender 5.1\blender.exe`
(adapter la variable `$blender` si autre version).

## 5. Clé API Roblox (pour l'upload)

1. https://create.roblox.com/dashboard/credentials → créer une clé Open Cloud
   avec les scopes **Assets (read/write)** et **legacy-asset:manage**.
2. La coller dans un fichier **`.roblox_key`** à la racine du repo
   (une seule ligne, rien d'autre). Ce fichier est ignoré par git.
3. Ton user id Roblox (pour `--creator user:<id>`) : visible dans l'URL de ton
   profil roblox.com.

## 6. Modèles (automatique)

Au premier lancement, les poids se téléchargent seuls :
- SDXL base → `models/` (~7 Go)
- Hunyuan3D-2mv → cache HuggingFace (~8 Go)
- rembg u2net → `~/.u2net`

Premier run donc lent (~20-30 min de téléchargements), ensuite ~12-18 min par
monstre.

## 7. C'est parti

Suivre **`final-readme.md`** : §1 déclarer un monstre, §2 tronc commun, puis
§3 (pipeline classique, visage projeté) ou §4 (pipeline hybride, tête de
brainrot fusionnée), §5 upload dans Roblox.
