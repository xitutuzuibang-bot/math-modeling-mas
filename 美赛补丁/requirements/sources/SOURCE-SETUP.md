# 导入冻结规则原件

[来源索引](index.json) 列出五份经复核原件的文件名和 SHA-256。原件由主办方或参赛资料提供，仓库分发索引及规则结构。初始化、任务包生成和检查均读取、校验五份原件。

- R、F、C 使用参赛资料中的参赛规则、论文格式规范和 2026 年 9 月修订章程。按索引的 `original_filename` 核对文件名称。这三份冻结原件尚无已核实的文件级公开链接。
- AI 使用 2026 年修订的人工智能工具使用规定。 [组委会通知](https://www.nmmcm.org.cn/News/220.html) · [PDF](https://www.nmmcm.org.cn/static/upload/file/20261112/1794456560134480.pdf)
- T 使用 2026 年秋季赛 LaTeX 模板压缩包。 [组委会通知](https://www.nmmcm.org.cn/News/218.html) · [ZIP](https://www.nmmcm.org.cn/static/upload/file/20261110/1794283053145164.zip)

将收到的文件存放到一个单独的目录，按索引的 `filename` 重命名每份文件。以下示例先校验暂存目录中的五份文件，再复制到补丁目录。已有文件仅在哈希相同时复用。

```powershell
$staging = 'path/to/staged-originals'
$destination = Join-Path $patchRoot 'requirements/sources'
$index = Get-Content -LiteralPath (Join-Path $destination 'index.json') -Raw | ConvertFrom-Json
foreach ($property in $index.sources.PSObject.Properties) {
    $entry = $property.Value
    $original = Join-Path $staging $entry.filename
    if (-not (Test-Path -LiteralPath $original -PathType Leaf)) {
        throw "Missing original $($entry.filename)"
    }
    if ((Get-FileHash -LiteralPath $original -Algorithm SHA256).Hash -ine $entry.sha256) {
        throw "SHA-256 mismatch for $($entry.filename)"
    }
    $target = Join-Path $destination $entry.filename
    if ((Test-Path -LiteralPath $target) -and
        (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ine $entry.sha256) {
        throw "Existing source differs from the frozen original $($entry.filename)"
    }
}
foreach ($property in $index.sources.PSObject.Properties) {
    $filename = $property.Value.filename
    $target = Join-Path $destination $filename
    if (-not (Test-Path -LiteralPath $target)) {
        Copy-Item -LiteralPath (Join-Path $staging $filename) -Destination $target
    }
}
```

各原件须与冻结摘要一致。缺少原件时向组委会或团队资料管理员申请相应版本。补丁不会下载赛事文件或替换已审核的规则。
