# Publie la version de src/optixplus/version.py depuis ce poste (lance par publier.cmd) :
#   1. controles : depot propre, branche main pas en retard sur origin, etiquette libre,
#      Release pas deja publiee, section de la version dans CHANGELOG.md
#   2. confidentialite (fichiers suivis et messages de commit), tests, traductions,
#      construction de l'installateur et du portable (tools/build.py)
#   3. etiquette vX.Y.Z, push atomique de main et de l'etiquette
#   4. Release GitHub : installateur, portable, leurs .sha256, notes tirees du CHANGELOG
# -Verifier : etapes 1 et 2 seulement, rien n'est etiquete, pousse ni publie.
#
# Termes interdits : fichier hors depot, OPTIXPLUS_TERMES_PRIVES ou
# %USERPROFILE%\.optixplus\termes-prives.txt. Un terme par ligne (mot entier, sans casse),
# "# ..." en commentaire, "dossier: <chemin>" ajoute le nom de chaque sous-dossier.

param([switch]$Verifier)

$ErrorActionPreference = "Stop"
$racine = Split-Path $PSScriptRoot -Parent
Set-Location $racine
$python = Join-Path $racine ".venv\Scripts\python.exe"
$env:QT_QPA_PLATFORM = "offscreen"
$env:QT_QPA_FONTDIR = "C:/Windows/Fonts"
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

function Etape([string]$texte) { Write-Host "== $texte" }

function Controler([string]$quoi) {
    if ($LASTEXITCODE -ne 0) { throw "$quoi en echec ($LASTEXITCODE)" }
}

function Controler-DepotPropre {
    $modifs = git status --porcelain
    Controler "git status"
    if ($modifs) { throw "Depot non propre, rien n'est publie :`n$($modifs -join "`n")" }
}

function Lire-TermesPrives {
    $fichier = $env:OPTIXPLUS_TERMES_PRIVES
    if (-not $fichier) { $fichier = Join-Path $env:USERPROFILE ".optixplus\termes-prives.txt" }
    if (-not (Test-Path $fichier)) { throw "Liste des termes interdits absente : $fichier" }
    $termes = foreach ($ligne in Get-Content $fichier -Encoding UTF8) {
        $ligne = $ligne.Trim()
        if (-not $ligne -or $ligne.StartsWith("#")) { continue }
        if ($ligne -match '^dossier:\s*(.+)$') {
            Get-ChildItem $Matches[1].Trim() -Directory | ForEach-Object { $_.Name -replace '_\d+$', '' }
        } else {
            $ligne
        }
    }
    $termes = @($termes | Sort-Object -Unique)
    if (-not $termes.Count) { throw "Liste des termes interdits vide : $fichier" }
    return $termes
}

function Controler-Confidentialite {
    $termes = Lire-TermesPrives
    $trouves = @()

    # Fichiers suivis : termes interdits (mot entier, sans casse)
    $motifs = $termes | ForEach-Object { "-e"; $_ }
    $lignes = git grep -n -I -i -w -F @motifs
    if ($LASTEXITCODE -gt 1) { throw "git grep en echec ($LASTEXITCODE)" }
    $trouves += $lignes

    # Fichiers suivis : libelles qui se lisent comme un prefixe client (Lbl_...), ce script excepte
    $lignes = git grep -n -I -E '\bLbl_' -- . ':!tools/publier.ps1'
    if ($LASTEXITCODE -gt 1) { throw "git grep en echec ($LASTEXITCODE)" }
    $trouves += $lignes

    # Fichiers suivis : adresses IP privees hors des plages de documentation et de test
    $permises = '^(10\.0\.0\.\d+|192\.168\.1\.\d+|127\.\d+\.\d+\.\d+)$'
    $ip = '(?<![\d.])(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})(?![\d.])'
    $lignes = git grep -n -I -E "(10|172|192)\.[0-9]+\.[0-9]+\.[0-9]+"
    if ($LASTEXITCODE -gt 1) { throw "git grep en echec ($LASTEXITCODE)" }
    foreach ($ligne in $lignes) {
        foreach ($m in [regex]::Matches($ligne, $ip)) {
            if ($m.Value -notmatch $permises) { $trouves += $ligne; break }
        }
    }

    # Messages de tous les commits
    $motif = '(?i)(?<![\p{L}\p{N}_])(' + (($termes | ForEach-Object { [regex]::Escape($_) }) -join '|') + ')(?![\p{L}\p{N}_])'
    $commits = git log --format="%h"
    Controler "git log"
    foreach ($commit in $commits) {
        $message = (git log -1 --format="%B" $commit) -join "`n"
        if ($message -match $motif) { $trouves += "commit $commit : $($Matches[1])" }
    }

    if ($trouves) { throw "Controle de confidentialite en echec :`n$($trouves -join "`n")" }
    Write-Host "OK  confidentialite ($($termes.Count) termes)"
}

Etape "Controles"
$version = & $python -c "import sys; sys.path.insert(0, 'src'); from optixplus.version import __version__; print(__version__)"
Controler "lecture de __version__"
$etiquette = "v$version"
$preversion = $version.Contains("-")
Write-Host "Version $version, etiquette $etiquette"

Controler-DepotPropre
$branche = git branch --show-current
if ($branche -ne "main") { throw "Publication depuis main seulement (branche courante : $branche)" }
git fetch --quiet --tags origin
Controler "git fetch"
if ([int](git rev-list --count HEAD..origin/main) -ne 0) { throw "main en retard sur origin/main" }
if (git tag --list $etiquette) {
    if ((git rev-list -n 1 $etiquette) -ne (git rev-parse HEAD)) { throw "Etiquette $etiquette deja posee sur un autre commit : monter la version" }
}
$publiees = gh release list --limit 100 --json tagName | ConvertFrom-Json
Controler "gh release list (gh auth status ?)"
if (@($publiees | Where-Object { $_.tagName -eq $etiquette }).Count) { throw "Release $etiquette deja publiee : monter la version" }

New-Item -ItemType Directory -Force (Join-Path $racine "dist") | Out-Null
$fichierNotes = Join-Path $racine "dist\notes.md"
$notes = & $python tools\build.py --notes $version
if ($LASTEXITCODE -ne 0) { throw "Section [$version] absente de CHANGELOG.md" }
[System.IO.File]::WriteAllText($fichierNotes, ($notes -join "`n"), (New-Object System.Text.UTF8Encoding($false)))

Etape "Confidentialite"
Controler-Confidentialite

Etape "Tests"
& $python -m pytest -p no:cacheprovider -n auto
Controler "pytest"

Etape "Traductions"
& $python tools\i18n_check.py
Controler "i18n_check"

Etape "Construction"
& $python tools\build.py
Controler "tools/build.py"
Controler-DepotPropre

$fichiers = foreach ($nom in "OptixPlus-Setup-$version.exe", "OptixPlus-Portable-$version.exe") {
    $chemin = Join-Path $racine "dist\$nom"
    $chemin
    "$chemin.sha256"
}
foreach ($fichier in $fichiers) {
    if (-not (Test-Path $fichier)) { throw "Fichier absent apres la construction : $fichier" }
}

if ($Verifier) {
    Write-Host "OK  verification seule, rien n'est publie"
    return
}

Etape "Etiquette et push"
if (-not (git tag --list $etiquette)) {
    git tag $etiquette
    Controler "git tag"
}
git push --atomic origin main $etiquette
Controler "git push"

Etape "Release GitHub"
$options = @()
if ($preversion) { $options += "--prerelease" }
# Coupures passageres de l'API GitHub (TLS handshake timeout...) : plusieurs essais
$essais = 5
foreach ($tentative in 1..$essais) {
    gh release create $etiquette @fichiers --title "OptixPlus $version" --notes-file $fichierNotes --verify-tag @options
    if ($LASTEXITCODE -eq 0) { break }
    # Restes de l'essai : Release complete (seule la reponse a ete perdue) ou brouillon a supprimer
    $json = gh release view $etiquette --json isDraft,assets
    if ($LASTEXITCODE -eq 0) {
        $release = $json | ConvertFrom-Json
        if (-not $release.isDraft -and $release.assets.Count -eq $fichiers.Count) { break }
        gh release delete $etiquette --yes
    }
    if ($tentative -eq $essais) { throw "Release $etiquette non creee apres $essais essais : relancer publier.cmd" }
    Start-Sleep -Seconds (30 * $tentative)
}
Write-Host "OK  OptixPlus $version publie"
