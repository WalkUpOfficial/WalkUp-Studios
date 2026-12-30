<#
  素材与版权配置助手（license_note）
  作用：给指定文件夹写入版权配置。只新增文件，绝不改动或删除已有内容。

  用法：
    双击 license_note.bat            → 交互选择文件夹与类型
    license_note.ps1 -TargetPath "D:\某目录" -Mode ThirdParty
    license_note.ps1 -TargetPath "D:\某目录" -Mode OwnCode -LicenseKind MIT
#>

param(
    [string]$TargetPath,
    [ValidateSet('OwnCode', 'ThirdParty', 'Mixed', 'QtRuntime')]
    [string]$Mode,
    [ValidateSet('MIT', 'GPL3')]
    [string]$LicenseKind
)

$ErrorActionPreference = 'Stop'

$script_directory = Split-Path -Parent $MyInvocation.MyCommand.Path
$author_name = 'WalkUp'
$copyright_year = '2026'

# ---------- 交互：选择文件夹 ----------

function Get-FolderPathByDialog {
    Add-Type -AssemblyName System.Windows.Forms
    $folder_dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $folder_dialog.Description = '请选择要写入版权配置的文件夹'
    $folder_dialog.ShowNewFolderButton = $false
    if ($folder_dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        return $folder_dialog.SelectedPath
    }
    return $null
}

function Show-ModeMenu {
    Write-Host ''
    Write-Host '这个目录里装的是什么？'
    Write-Host '  1  我自己写的代码        → 写 LICENSE + 版权说明'
    Write-Host '  2  别人的素材            → 写第三方声明 + 从版本库排除'
    Write-Host '  3  两者混放              → LICENSE + 第三方声明 + 排除规则'
    Write-Host '  4  Qt / PyQt6 运行库     → 写 GPLv3 + 组件声明（满足授权要求）'
    Write-Host '  0  退出'
    Write-Host ''
    while ($true) {
        $answer = Read-Host '输入序号'
        switch ($answer) {
            '1' { return 'OwnCode' }
            '2' { return 'ThirdParty' }
            '3' { return 'Mixed' }
            '4' { return 'QtRuntime' }
            '0' { return $null }
            default { Write-Host '只能输 0 / 1 / 2 / 3 / 4' }
        }
    }
}

function Show-LicenseMenu {
    Write-Host ''
    Write-Host '用哪个许可证？'
    Write-Host '  1  MIT       → 宽松，别人可闭源使用'
    Write-Host '  2  GPLv3     → 与 PyQt6 一致，别人改后必须开源'
    Write-Host ''
    while ($true) {
        $answer = Read-Host '输入序号'
        switch ($answer) {
            '1' { return 'MIT' }
            '2' { return 'GPL3' }
            default { Write-Host '只能输 1 / 2' }
        }
    }
}

# ---------- 许可证正文 ----------

function Get-MitLicenseText {
    return @"
MIT License

Copyright (c) $copyright_year $author_name

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"@
}

function Get-GplLicenseText {
    $gpl_candidate_list = @(
        'E:\WalkUp-Studios\Making\WUP-McG\LICENSE',
        'E:\WalkUp-Studios\LICENSE',
        (Join-Path $script_directory 'gpl-3.0.txt')
    )
    foreach ($candidate_path in $gpl_candidate_list) {
        if ((Test-Path -LiteralPath $candidate_path) -and ((Get-Item -LiteralPath $candidate_path).Length -gt 20000)) {
            return (Get-Content -LiteralPath $candidate_path -Raw)
        }
    }
    Write-Host '本地没有 GPLv3 全文，尝试下载……'
    $temporary_path = Join-Path $env:TEMP 'gpl-3.0.txt'
    Invoke-WebRequest -Uri 'https://www.gnu.org/licenses/gpl-3.0.txt' -OutFile $temporary_path -TimeoutSec 40
    return (Get-Content -LiteralPath $temporary_path -Raw)
}

# ---------- 写文件 ----------

function Save-TextFile {
    param(
        [string]$FilePath,
        [string]$Content
    )
    if (Test-Path -LiteralPath $FilePath) {
        Write-Host ("[跳过] 已存在：" + (Split-Path -Leaf $FilePath))
        return $false
    }
    Set-Content -LiteralPath $FilePath -Value $Content -Encoding utf8
    Write-Host ("[写入] " + $FilePath)
    return $true
}

function New-LicenseFile {
    param([string]$FolderPath, [string]$Kind)
    $license_path = Join-Path $FolderPath 'LICENSE'
    if ($Kind -eq 'MIT') {
        return (Save-TextFile -FilePath $license_path -Content (Get-MitLicenseText))
    }
    return (Save-TextFile -FilePath $license_path -Content (Get-GplLicenseText))
}

function New-CopyrightNoteFile {
    param([string]$FolderPath, [string]$Kind)
    $identifier = if ($Kind -eq 'MIT') { 'MIT' } else { 'GPL-3.0-or-later' }
    $content = @"
# 版权与许可

Copyright (C) $copyright_year $author_name

SPDX-License-Identifier: $identifier

本目录中的原创代码依据 $identifier 授权，许可证全文见同目录 LICENSE 文件。

生成时间：$(Get-Date -Format 'yyyy-MM-dd HH:mm')
"@
    return (Save-TextFile -FilePath (Join-Path $FolderPath 'COPYRIGHT.md') -Content $content)
}

function Get-FolderInventory {
    param([string]$FolderPath)
    $entry_list = Get-ChildItem -LiteralPath $FolderPath -Force |
        Where-Object { $_.Name -notin @('LICENSE', 'NOTICE.md', 'COPYRIGHT.md', '.gitignore') } |
        Select-Object -First 20
    if (-not $entry_list) { return '（空目录）' }
    return (($entry_list | ForEach-Object {
        $name = $_.Name
        if ($_.PSIsContainer) { "  - $name/（文件夹）" } else { "  - $name" }
    }) -join "`n")
}

function New-ThirdPartyNoticeFile {
    param([string]$FolderPath)
    $inventory = Get-FolderInventory -FolderPath $FolderPath
    $content = @"
# 第三方素材声明

本目录包含**并非由 $author_name 创作**的素材。

- 版权归各自原作者所有，**不**在本仓库代码许可证（LICENSE）的覆盖范围内。
- 收录目的仅为学习、研究与本地演示，**未获得再分发授权**。
- 未经权利人许可，请勿将本目录内容用于商业用途或再次分发。
- 若你是权利人并希望移除，请联系作者，我们会尽快删除。

## 素材清单

$inventory

生成时间：$(Get-Date -Format 'yyyy-MM-dd HH:mm')
"@
    return (Save-TextFile -FilePath (Join-Path $FolderPath 'NOTICE.md') -Content $content)
}

function New-GitIgnoreFile {
    param([string]$FolderPath)
    $content = @"
# 本目录包含第三方素材，不纳入版本库（声明文件除外）
*
!NOTICE.md
"@
    return (Save-TextFile -FilePath (Join-Path $FolderPath '.gitignore') -Content $content)
}

function New-QtRuntimeNoticeFile {
    param([string]$FolderPath)
    $content = @"
# 第三方组件声明：PyQt6 / Qt 运行库

本目录存放的是**第三方二进制文件**，不属于 $author_name 的作品：

- **PyQt6**（Riverbank Computing Limited）— 授权 GPLv3
- **Qt 6.11 运行库**（The Qt Company）— 授权 LGPLv3 / GPLv3

## 用途

供本项目在未安装 PyQt6 的机器上加载图形界面。**未对以上组件做任何修改**。

## 授权

随本目录分发的 PyQt6 依据 GPLv3 授权，许可证全文见同目录 LICENSE 文件。
如不接受该授权，请改用 PyQt6 商业授权，或改用 LGPL 授权的 PySide6。

## 源码获取

- PyQt6：<https://pypi.org/project/PyQt6/> 或 <https://riverbankcomputing.com/software/pyqt/download>
- Qt：<https://download.qt.io/> 或 <https://code.qt.io/>

## 说明

本目录内所有文件的版权归各自权利人所有。本仓库自己的代码见项目根目录 LICENSE。

生成时间：$(Get-Date -Format 'yyyy-MM-dd HH:mm')
"@
    return (Save-TextFile -FilePath (Join-Path $FolderPath 'THIRD-PARTY-NOTICE.md') -Content $content)
}

# ---------- 主流程 ----------

Write-Host ''
Write-Host '==== 素材与版权配置助手 ====' -ForegroundColor Cyan

if (-not $TargetPath) {
    $TargetPath = Get-FolderPathByDialog
    if (-not $TargetPath) {
        Write-Host '没有选择文件夹，退出。'
        exit 0
    }
}

if (-not (Test-Path -LiteralPath $TargetPath)) {
    Write-Host ("[错误] 目录不存在：" + $TargetPath) -ForegroundColor Red
    exit 1
}

Write-Host ("目标目录：" + $TargetPath) -ForegroundColor Yellow

if (-not $Mode) {
    $Mode = Show-ModeMenu
    if (-not $Mode) {
        Write-Host '已取消。'
        exit 0
    }
}

if (($Mode -eq 'OwnCode' -or $Mode -eq 'Mixed') -and -not $LicenseKind) {
    $LicenseKind = Show-LicenseMenu
}

$written_count = 0

if ($Mode -eq 'OwnCode') {
    if (New-LicenseFile -FolderPath $TargetPath -Kind $LicenseKind) { $written_count++ }
    if (New-CopyrightNoteFile -FolderPath $TargetPath -Kind $LicenseKind) { $written_count++ }
}
elseif ($Mode -eq 'ThirdParty') {
    if (New-ThirdPartyNoticeFile -FolderPath $TargetPath) { $written_count++ }
    if (New-GitIgnoreFile -FolderPath $TargetPath) { $written_count++ }
}
elseif ($Mode -eq 'Mixed') {
    if (New-LicenseFile -FolderPath $TargetPath -Kind $LicenseKind) { $written_count++ }
    if (New-CopyrightNoteFile -FolderPath $TargetPath -Kind $LicenseKind) { $written_count++ }
    if (New-ThirdPartyNoticeFile -FolderPath $TargetPath) { $written_count++ }
    if (New-GitIgnoreFile -FolderPath $TargetPath) { $written_count++ }
}
elseif ($Mode -eq 'QtRuntime') {
    if (New-LicenseFile -FolderPath $TargetPath -Kind 'GPL3') { $written_count++ }
    if (New-QtRuntimeNoticeFile -FolderPath $TargetPath) { $written_count++ }
}

Write-Host ''
Write-Host ("完成，写入 $written_count 个文件。") -ForegroundColor Green

if ($Mode -eq 'ThirdParty' -or $Mode -eq 'Mixed') {
    Write-Host ''
    Write-Host '提示：如果这个目录已经被 git 跟踪过，.gitignore 不会自动把它移出版本库。'
    Write-Host ('    需要执行：git rm --cached -r "' + $TargetPath + '"')
}
