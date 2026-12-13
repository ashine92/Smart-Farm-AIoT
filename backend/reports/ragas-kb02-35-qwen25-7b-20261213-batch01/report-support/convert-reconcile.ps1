param([switch]$IncludeKB01)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$source=Join-Path $PSScriptRoot 'report.xlsx'
$stem=if($IncludeKB01){'KB01-KB35-results'}else{'KB02-KB35-results'}
$dest=Join-Path $root ($stem+'.xls')
$data=Get-Content (Join-Path $root ($stem+'.json')) -Raw -Encoding utf8 | ConvertFrom-Json
$count=$data.cases.Count
$lastRow=6+$count
$meanRow=$lastRow+3
if(Test-Path -LiteralPath $dest){throw 'Refusing to overwrite final XLS'}
$excel=$null
$book=$null
$checks=@{}
try {
    $excel=New-Object -ComObject Excel.Application
    $excel.Visible=$false
    $excel.DisplayAlerts=$false
    $excel.AutomationSecurity=3
    $book=$excel.Workbooks.Open($source,0,$true)
    $book.CheckCompatibility=$false
    $excel.CalculateFull()
    $snapshots=@{}
    foreach($sheet in $book.Worksheets){
        $used=$sheet.UsedRange
        $snapshots[$sheet.Name]=@{Address=$used.Address();Values=$used.Value2;Rows=$used.Rows.Count;Columns=$used.Columns.Count}
    }
    $book.Worksheets.Item('Ket qua').Activate()
    $book.SaveAs($dest,56)
    $book.Close($false)
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($book)
    $book=$excel.Workbooks.Open($dest,0,$true)
    if($book.FileFormat -ne 56){throw 'Expected Excel 97-2003 BIFF8'}
    $excel.CalculateFull()
    $cells=0
    foreach($sheet in $book.Worksheets){
        $original=$snapshots[$sheet.Name]
        $values=$sheet.Range($original.Address).Value2
        for($r=1;$r -le $original.Rows;$r++){
            for($c=1;$c -le $original.Columns;$c++){
                $expected=$original.Values[$r,$c]
                $actual=$values[$r,$c]
                if($expected -is [double]){
                    if($actual -isnot [double] -or [Math]::Abs($expected-$actual) -gt 0.000000000001){throw "Numeric mismatch $($sheet.Name) row $r col $c"}
                } elseif($actual -cne $expected){throw "Value mismatch $($sheet.Name) row $r col $c"}
                $cells++
            }
        }
        $checks[$sheet.Name]=@{rows=$original.Rows;columns=$original.Columns;all_saved_values_match=$true}
    }
    $main=$book.Worksheets.Item('Ket qua')
    $values=$main.Range("B7:M$lastRow").Value2
    $keys=@('CP','CR','F','RR')
    for($i=0;$i -lt $count;$i++){
        $row=$data.cases[$i]
        if($values[($i+1),1] -cne $row.case_id){throw 'Case order differs from JSON'}
        for($j=0;$j -lt 4;$j++){
            $metric=$row.metrics.($keys[$j])
            $actual=$values[($i+1),($j+3)]
            if($metric.status -eq 'SCORED'){
                if($actual -isnot [double] -or [Math]::Abs($actual-$metric.score) -gt 0.000000000001){throw "Score differs from JSON: $($row.case_id) $($keys[$j])"}
            } elseif($null -ne $actual){throw 'Missing metric was converted to a value'}
        }
    }
    $summary=$main.Range("D${meanRow}:G${meanRow}").Value2
    for($j=0;$j -lt 4;$j++){
        if([Math]::Abs($summary[1,($j+1)]-$data.summary.($keys[$j]).mean) -gt 0.000000000001){throw 'Mean differs from JSON'}
    }
    if([Math]::Abs($main.Range("L$meanRow").Value2-$data.summary.cost_from_actual_usage_usd) -gt 0.000000000001){throw 'Cost differs from JSON'}
    $book.Close($false)
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($book)
    $book=$null
    $signature=[BitConverter]::ToString([IO.File]::ReadAllBytes($dest)[0..7])
    if($signature -ne 'D0-CF-11-E0-A1-B1-1A-E1'){throw 'Missing OLE BIFF8 container signature'}
    $result=@{format='BIFF8 XLS';signature=$signature;cases_checked=$count;cells_compared=$cells;scores_and_cost_match_json=$true;sheets=$checks;sha256=(Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash}
    $result | ConvertTo-Json -Depth 6 | Set-Content (Join-Path $PSScriptRoot 'xls-verification.json') -Encoding utf8
    $result | ConvertTo-Json -Depth 6
} finally {
    if($null -ne $book){$book.Close($false);[void][Runtime.InteropServices.Marshal]::ReleaseComObject($book)}
    if($null -ne $excel){$excel.Quit();[void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)}
}
