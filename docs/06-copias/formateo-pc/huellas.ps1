# Homelab: huella SHA-256 de cada archivo de una carpeta del PC, para comprobar en el
# servidor, archivo por archivo, que su copia es idéntica. SOLO LEE.
# Uso, en PowerShell normal (con los programas cerrados):
#   powershell -ExecutionPolicy Bypass -File "\\<IP_SERVIDOR>\formateo\huellas.ps1" -Origen "$env:USERPROFILE" -Nombre perfil -Fuera "$env:LOCALAPPDATA\Temp"
# Deja <Nombre>-huellas.tsv junto al script: huella, tamaño y ruta relativa.
# -Fuera admite varias carpetas separadas por comas: con -File llegan como un solo texto.
# Salta los enlaces y uniones (como robocopy /XJ). Lo que no puede leer sale como SIN-LEER.
param(
    [Parameter(Mandatory)][string]$Origen,
    [Parameter(Mandatory)][string]$Nombre,
    [string[]]$Fuera = @()
)
$ErrorActionPreference = 'Stop'
$origen = (Resolve-Path -LiteralPath $Origen).ProviderPath.TrimEnd('\')
$salida = Join-Path $PSScriptRoot "$Nombre-huellas.tsv"
$fuera = @($Fuera | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().Trim('"').Trim("'").TrimEnd('\') } | Where-Object { $_ })
$sha = [System.Security.Cryptography.SHA256]::Create()
$w = New-Object System.IO.StreamWriter($salida, $false, (New-Object System.Text.UTF8Encoding($false)))
$n = 0L; $sinLeer = 0L; $omitidos = 0L; $bytes = 0L
$pila = New-Object System.Collections.Generic.Stack[System.IO.DirectoryInfo]
$pila.Push([System.IO.DirectoryInfo]::new($origen))
function Rel([string]$ruta) { ($ruta.Substring($origen.Length).TrimStart('\')) -replace '\\', '/' }
try {
    while ($pila.Count -gt 0) {
        $d = $pila.Pop()
        try { $hijos = @($d.EnumerateFileSystemInfos()) }
        catch { $w.WriteLine("SIN-LEER`t-`t$(Rel $d.FullName)/"); $sinLeer++; continue }
        foreach ($h in $hijos) {
            if ($h -is [System.IO.DirectoryInfo]) {
                if ($h.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { continue }
                if ($fuera -notcontains $h.FullName) { $pila.Push($h) }
                continue
            }
            $rel = Rel $h.FullName
            if ($h.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                $w.WriteLine("OMITIDO`t$($h.Length)`t$rel"); $omitidos++; continue
            }
            try {
                $s = [System.IO.File]::Open($h.FullName, 'Open', 'Read', 'ReadWrite')
                try { $hx = [BitConverter]::ToString($sha.ComputeHash($s)).Replace('-', '').ToLower() }
                finally { $s.Dispose() }
                $w.WriteLine("$hx`t$($h.Length)`t$rel"); $n++; $bytes += $h.Length
                if ($n % 5000 -eq 0) { Write-Host ("  {0} archivos, {1} GB" -f $n, [math]::Round($bytes / 1GB, 1)) }
            } catch { $w.WriteLine("SIN-LEER`t$($h.Length)`t$rel"); $sinLeer++ }
        }
    }
} finally { $w.Dispose() }
Write-Host ("Hecho: {0} archivos ({1} GB), {2} sin leer y {3} enlaces omitidos. Huellas en {4}" -f $n, [math]::Round($bytes / 1GB, 1), $sinLeer, $omitidos, $salida) -ForegroundColor Green
