# Кириллица в консоли на любой Windows: UTF-8 и шрифт, в котором есть русские буквы.
# На английской системе растровый шрифт консоли показывает вместо них знаки вопроса.
try {
  [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
  $OutputEncoding = [Console]::OutputEncoding
  Add-Type -Namespace Praktikum -Name Con -MemberDefinition @'
[StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
public struct FontInfo { public uint cb; public uint n; public short w; public short h; public int family; public int weight;
  [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string face; }
[DllImport("kernel32.dll")] public static extern IntPtr GetStdHandle(int n);
[DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern bool GetCurrentConsoleFontEx(IntPtr h, bool max, ref FontInfo f);
[DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern bool SetCurrentConsoleFontEx(IntPtr h, bool max, ref FontInfo f);
'@
  $f = New-Object Praktikum.Con+FontInfo
  $f.cb = [Runtime.InteropServices.Marshal]::SizeOf($f)
  $out = [Praktikum.Con]::GetStdHandle(-11)
  if ([Praktikum.Con]::GetCurrentConsoleFontEx($out, $false, [ref]$f) -and $f.face -notin 'Consolas','Lucida Console','Cascadia Mono','Cascadia Code') {
    $f.face = 'Consolas'; $f.family = 54; $f.weight = 400; $f.w = 0; if ($f.h -lt 16) { $f.h = 16 }
    [void][Praktikum.Con]::SetCurrentConsoleFontEx($out, $false, [ref]$f)
  }
} catch { }

# Итог обычным окном Windows: от шрифта консоли не зависит.
function Show-Result([string]$Text, [bool]$Good) {
  try {
    Add-Type -AssemblyName System.Windows.Forms
    $icon = if ($Good) { 'Information' } else { 'Warning' }
    $owner = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false }
    [void][System.Windows.Forms.MessageBox]::Show($owner, $Text, "Практикум KiCad 10 — версия $Version", 'OK', $icon)
    $owner.Dispose()
  } catch { }
}
