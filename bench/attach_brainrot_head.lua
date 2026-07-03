-- MODE TÊTE-BRAINROT — greffe Studio (exécuter via MCP execute_luau).
-- Le corps doit être un modèle SANS TÊTE produit par bl_remove_head.py
-- avec keep_frac=0.35 (MOIGNON de cou conservé : le trou est plus petit que
-- la tête greffée qui le recouvre — verdict user : trou pleine-tête trop gros).
-- (toggle ON de la pipeline : BRAINROT_HEAD=<nom> => on SAUTE la projection
-- de visage et on décapite). Corps écorché v2 = assetId 106895367914321.
--
-- v3 VALIDÉE (2026-07-02) : on greffe une tête PROPRE de notre bibliothèque
-- ServerStorage.PipelineBrainrotHeads (têtes découpées localement puis
-- ré-uploadées comme NOS assets — voir la chaîne :
--   rbx_mesh_fetch.py <meshId> tete.glb        (télécharge + parse le mesh)
--   cut_brainrot_head.py tete.glb clean.glb    (coupe parasites + RECENTRE)
--   bl_glb2fbx.py clean.glb clean.fbx          (couleurs LINEAR obligatoire !)
--   roblox_upload.py --type Model              (=> notre assetId)
-- CrocHead (Bombardiro) = assetId 104864486814439, dans la bibliothèque.
--
-- Leçons :
--  * l'origine RECENTRÉE par cut_brainrot_head rend la math Size/2 EXACTE
--    (les MeshParts bruts de la map ont souvent une origine décentrée : le
--    rendu ne remplit pas la boîte Size => jamais de math sur un mesh brut) ;
--  * export FBX des couleurs par sommet : colors_type="LINEAR" sinon double
--    conversion sRGB = couleurs délavées au réimport Roblox ;
--  * bbox du corps AVANT de parenter la greffe ; positionner PUIS parenter ;
--  * ATTENTION : l'aller-retour GLB→Blender→FBX INVERSE l'axe long (vérifié) —
--    pour CrocHead (asset 104864486814439) le museau = +Z part
--    => lookAlong(pos, look) * Angles(0, pi, 0) ;
--  * échelle : largeur tête ≈ 30% de la largeur d'épaules ;
--  * hauteur : centre à topY - 0.30*hauteurTête (la bbox du corps inclut les
--    pointes d'épaules) ; arrière du crâne 0.8 stud derrière le centre du
--    corps ; museau +8° vers le haut.

local MONSTER_NAME = "HybridBrainrotTest"   -- modèle sans tête dans workspace
local HEAD_NAME = "CrocHead"                -- dans ServerStorage.PipelineBrainrotHeads

local body = workspace:FindFirstChild(MONSTER_NAME)
assert(body, "corps introuvable: " .. MONSTER_NAME)
local old = body:FindFirstChild("BrainrotHead")
if old then old:Destroy() end

local bcf, bsize = body:GetBoundingBox()    -- AVANT la greffe
local look = body:GetPivot().LookVector

-- ANCRAGE MOIGNON par raycast (v2 hybride saurien, 2026-07-02) : les
-- heuristiques bbox (topY - x%) échouent sur les corps voûtés (la bosse
-- dorsale domine la bbox, le cou est loin en avant et décentré). On tire des
-- rayons HORIZONTAUX depuis l'avant, hauteurs 50-90% du corps, et on prend le
-- CENTROÏDE des impacts dans la bande avant (1.2 stud) = face du moignon.
-- (rayons VERTICAUX = piège : ils accrochent le sommet de la bosse dorsale.)
local geo = {}
for _, d in ipairs(body:GetDescendants()) do
  if d:IsA("BasePart") then table.insert(geo, d) end
end
local params = RaycastParams.new()
params.FilterType = Enum.RaycastFilterType.Include
params.FilterDescendantsInstances = geo
local bottomY = bcf.Position.Y - bsize.Y / 2
local hits, maxFwd = {}, -math.huge
for iy = 0, 14 do
  local y = bottomY + bsize.Y * (0.50 + 0.40 * iy / 14)
  for ix = -8, 8 do
    local x = bcf.Position.X + ix * (bsize.X * 0.25) / 8
    local origin = Vector3.new(x, y, bcf.Position.Z) + look * (bsize.Z * 1.2)
    local hit = workspace:Raycast(origin, -look * (bsize.Z * 2), params)
    if hit then
      local fwd = (hit.Position - bcf.Position):Dot(look)
      table.insert(hits, { p = hit.Position, fwd = fwd })
      if fwd > maxFwd then maxFwd = fwd end
    end
  end
end
local sum, n = Vector3.new(), 0
for _, h in ipairs(hits) do
  if h.fwd > maxFwd - 1.2 then sum = sum + h.p; n = n + 1 end
end
assert(n > 0, "aucun impact de raycast sur le corps")
local anchor = sum / n

local src = game.ServerStorage.PipelineBrainrotHeads:FindFirstChild(HEAD_NAME)
assert(src, "tête introuvable: " .. HEAD_NAME)
local head = src:Clone()
head.Name = "BrainrotHead"
head.Parent = workspace

-- échelle : largeur tête = 25% de la HAUTEUR du corps (robuste à la pose,
-- équivaut aux 30% d'épaules validés sur l'écorché)
head.Size = head.Size * ((bsize.Y * 0.25) / head.Size.X)
local hlen, hht = head.Size.Z, head.Size.Y

local pos = Vector3.new(anchor.X, anchor.Y + hht * 0.20, anchor.Z) + look * (hlen * 0.05)
-- flip 180° : museau CrocHead = +Z part (le roundtrip GLB→FBX inverse l'axe)
head.CFrame = CFrame.lookAlong(pos, look) * CFrame.Angles(math.rad(8), 0, 0)
    * CFrame.Angles(0, math.pi, 0)
head.Anchored = true
head.CanCollide = false
head.Parent = body
return "greffe OK: " .. HEAD_NAME .. " sur " .. MONSTER_NAME .. " pos=" .. tostring(head.Position)
