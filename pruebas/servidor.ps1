# Servidor local solo para probar (http://localhost:8768). No sale a la red.
$raiz = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$s = New-Object System.Net.HttpListener
$s.Prefixes.Add('http://localhost:8768/')
$s.Start()
Write-Output 'Listo en http://localhost:8768'
while ($s.IsListening) {
  $c = $s.GetContext()
  $ruta = $c.Request.Url.AbsolutePath.TrimStart('/')
  if (-not $ruta) { $ruta = 'pruebas/index.html' }
  $f = [IO.Path]::GetFullPath((Join-Path $raiz $ruta))
  if ($f.StartsWith($raiz + '\') -and (Test-Path $f -PathType Leaf)) {
    $b = [IO.File]::ReadAllBytes($f)
    $tipo = 'text/plain; charset=utf-8'
    if ($f -like '*.html') { $tipo = 'text/html; charset=utf-8' }
    if ($f -like '*.js') { $tipo = 'text/javascript; charset=utf-8' }
    $c.Response.ContentType = $tipo
    $c.Response.Headers.Add('Cache-Control', 'no-store')
    $c.Response.OutputStream.Write($b, 0, $b.Length)
  } else { $c.Response.StatusCode = 404 }
  $c.Response.Close()
}
