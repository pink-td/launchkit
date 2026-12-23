# Native Windows OCR, local images only. Paths come from the acquisition worker.
$ErrorActionPreference='Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$bridge=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.IsGenericMethod -and $_.GetGenericArguments().Length -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'} | Select-Object -First 1
function Read-AsyncValue($op,$type) {
    $task=$bridge.MakeGenericMethod($type).Invoke($null,@($op))
    $task.GetAwaiter().GetResult()
}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if(!$engine){exit 0}
foreach($p in $args){
    $stream=$null
    $bmp=$null
    try {
        $file=Read-AsyncValue ([Windows.Storage.StorageFile]::GetFileFromPathAsync($p)) ([Windows.Storage.StorageFile])
        $stream=Read-AsyncValue ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $decoder=Read-AsyncValue ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bmp=Read-AsyncValue ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $result=Read-AsyncValue ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
        $rows=foreach($line in $result.Lines){
            $w=@($line.Words)
            if($w.Count -lt 1){continue}
            $a=$w[0].BoundingRect
            $b=$w[-1].BoundingRect
            [PSCustomObject]@{s=$line.Text;x=$a.X;y=$a.Y;r=$b.X+$b.Width;h=$a.Height}
        }
        [PSCustomObject]@{file=$file.Name;rows=@($rows)} | ConvertTo-Json -Depth 4 -Compress
    } catch { [Console]::Error.WriteLine(($_.Exception.Message+$_.ScriptStackTrace)) }
    finally {if($bmp){$bmp.Dispose()};if($stream){$stream.Dispose()}}
}
