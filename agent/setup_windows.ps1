# Ejecutar como Administrador una sola vez en cada PC del aula

# Deshabilitar DoH en Windows
Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\Dnscache\Parameters" `
    -Name "EnableAutoDoH" -Value 0 -Type DWord -Force

# Deshabilitar DoH y cliente DNS propio en Chrome
$p = "HKLM:\SOFTWARE\Policies\Google\Chrome"
New-Item -Path $p -Force | Out-Null
Set-ItemProperty -Path $p -Name "DnsOverHttpsMode" -Value "off" -Type String -Force
Set-ItemProperty -Path $p -Name "BuiltInDnsClientEnabled" -Value 0 -Type DWord -Force

# Deshabilitar DoH y cliente DNS propio en Edge
$p = "HKLM:\SOFTWARE\Policies\Microsoft\Edge"
New-Item -Path $p -Force | Out-Null
Set-ItemProperty -Path $p -Name "DnsOverHttpsMode" -Value "off" -Type String -Force
Set-ItemProperty -Path $p -Name "BuiltInDnsClientEnabled" -Value 0 -Type DWord -Force

# Deshabilitar DoH en Firefox (si esta instalado)
$firefoxDir = "C:\Program Files\Mozilla Firefox\distribution"
New-Item -Path $firefoxDir -ItemType Directory -Force | Out-Null
@'
{
  "policies": {
    "DNSOverHTTPS": { "Enabled": false, "Locked": true }
  }
}
'@ | Set-Content -Path "$firefoxDir\policies.json" -Encoding UTF8

Write-Host "Listo. Reinicia los navegadores para que surta efecto." -ForegroundColor Green
