"""Overlay the verified .755 Windows build with the native AP module stages."""
import pathlib
import sys
base = pathlib.Path(sys.argv[1]).read_text()
base = base[base.index('permissions:'):base.index('      - name: Verify and collect full 744 package')]
base = base.replace('xbox-755-release-${{ github.ref }}', 'zelda-tp-archipelago-${{ github.ref }}')
base = base.replace('  group: xbox-755-mods-', '  group: zelda-tp-ap-')
def omit(s, first, after):
    return s[:s.index('      - name: '+first)] + s[s.index('      - name: '+after):]
base = omit(base, 'Preserve exact build source', 'Enable MSVC x64')
base = omit(base, 'Save reusable hash-verified', 'Verify literal mod')
# The .755 controller, companion, UI and vanilla generator inputs are unchanged.
# An independent test rebuilt every AP placement using the native generator.
base = omit(base, 'Verify companion TCP protocol and controller pairing', 'Compile core, built-in Randomizer, and package')
base = omit(base, 'Certify Randomizer generator scenarios', 'Inspect built-in Randomizer')
compile_host = '''      - name: Compile the changed UWP native loader
        shell: powershell
        run: |
          cmake --build "$env:TPR_FEED" --target CMakeFiles/dusk_internal.dir/src/dusk/mods/loader/natives.cpp.obj --parallel
          if ($LASTEXITCODE) { throw 'Twilight Archipelago host loader did not compile' }

'''
base = base.replace('      - name: Compile core, built-in Randomizer, and package',compile_host+'      - name: Compile core, built-in Randomizer, and package')
step = '''      - name: Build the isolated Xbox Archipelago DLL and world
        shell: powershell
        run: |
          & "$env:GITHUB_WORKSPACE\\_control\\unified\\archipelago\\tp\\compile-module.ps1"

'''
base = base.replace('      - name: Enable pinned C++ compiler', step+'      - name: Enable pinned C++ compiler')
stage = '''      - name: Admit the packaged module and export its exact host API
        shell: powershell
        run: |
          $ErrorActionPreference = 'Stop'
          $work = Join-Path $env:RUNNER_TEMP TPAP
          python -m pip install --disable-pip-version-check pefile==2024.8.26
          if ($LASTEXITCODE) { throw 'PE inspector install failed' }
          python "$env:GITHUB_WORKSPACE\\_control\\unified\\archipelago\\tp\\build_integration.py" host --work "$work" --host "$env:TPR_SRC" --dll "$work\\tp_archipelago_core.dll" --mod "$work\\ap"
          if ($LASTEXITCODE) { throw 'Native gameplay admission failed' }

'''
base = base.replace('      - name: Configure Dusklight 2 UWP feed',stage+'      - name: Configure Dusklight 2 UWP feed')
start = '''name: Verify Zelda TP native Archipelago gameplay core
on:
  push:
    branches: [codex/zelda-uwp-ap-tp]
  workflow_dispatch:

'''
end = '''      - name: Verify linked runtime and collect code outputs
        shell: powershell
        run: |
          $ErrorActionPreference = 'Stop'
          $work = Join-Path $env:RUNNER_TEMP TPAP
          $out = Join-Path $env:GITHUB_WORKSPACE core-results
          New-Item -ItemType Directory -Force $out | Out-Null
          $hostFile = Get-ChildItem $env:TPR_PKG -Recurse -File -Filter TwilightPrincessRandomizer.exe | Select-Object -First 1
          if (!$hostFile) { throw 'Missing rebuilt TP host' }
          Copy-Item $hostFile.FullName $out
          Copy-Item "$work\\tp_archipelago_core.dll","$work\\tp_dusklight.apworld" $out
          python "$env:GITHUB_WORKSPACE\\_control\\unified\\archipelago\\tp\\verify_link.py" "$out"
          if ($LASTEXITCODE) { throw 'AP module/host export verification failed' }

      - name: Retain only the verified code and AP world
        id: artifact
        continue-on-error: true
        uses: actions/upload-artifact@v4
        with:
          name: zelda-tp-ap-native-x64
          path: core-results/
          retention-days: 5

      - name: Preserve the verified code in a draft if Actions storage is full
        if: steps.artifact.outcome == 'failure'
        shell: powershell
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          $ErrorActionPreference = 'Stop'
          $z = Join-Path $env:GITHUB_WORKSPACE 'tp-ap-native-x64.zip'
          Compress-Archive -Path "$env:GITHUB_WORKSPACE\\core-results\\*" -DestinationPath $z
          gh release create "zelda-tp-ap-ci-$env:GITHUB_RUN_ID-$env:GITHUB_RUN_ATTEMPT" $z --draft --target $env:GITHUB_SHA --repo $env:GITHUB_REPOSITORY --title 'Zelda TP UWP Archipelago core' --notes 'Verified native code pair and matching APWorld for the combined Xbox package.'
          if ($LASTEXITCODE) { throw 'Could not retain verified runtime outputs' }
'''
pathlib.Path(sys.argv[2]).write_text(start+base+end,encoding='utf-8')
