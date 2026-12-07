import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const R=path.dirname(fileURLToPath(import.meta.url));
const rt='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-1169-0_26.1130.1169.0_x64__3k8sg7r9htsxt/dependencies';
process.env.RUNTIME_NODE_MODULES=rt+'/node/node_modules';
const sk='C:/Users/mmc/.codex/plugins/cache/openai-primary-runtime/presentations/26.1130.11929/skills/presentations';
const {finalizePresentation}=await import(pathToFileURL(sk+'/container_tools/artifact_tool_utils.mjs'));
const meta=JSON.parse(await fs.readFile(R+'/build/appendix_meta.json','utf8'));
const src=R+'/source/MASKCO_静态冷链模型汇报_统一前瞻实验_20261121.pptx';
const options={workspaceDir:R,candidatePath:R+'/build/reviewed.pptx',finalPath:R+'/versions/v02/MASKCO_静态冷链完整汇报_20261203_v02.pptx',pythonExecutable:rt+'/python/python.exe',integrityValidatorPath:sk+'/container_tools/inspect_presentation_package_integrity.py',layoutValidatorPath:sk+'/container_tools/inspect_presentation_layout_geometry.py',layoutArgs:['--expected-slide-size-emu','12192000,6858000','--cover-role','preserve',...[...new Set(meta.tableSlides.map(n=>n+20))].flatMap(n=>['--require-native-table-slide',String(n)])],sourcePresentationPath:src,sourceTemplatePath:src,requestedSlideCount:55,requiredNativeTableOwnerSlides:[...new Set(meta.tableSlides.map(n=>n+20))],requiredNativeChartOwnerSlides:[25,29,34],materializeLiteralChartWorkbooks:true,chartSources:JSON.parse(await fs.readFile(R+'/build/chart_sources.json','utf8')),fontPolicy:{basis:'reference',families:['华文楷体','Times New Roman','方正小标宋简体','等线'],referencePath:src,referenceSha256:createHash('sha256').update(await fs.readFile(src)).digest('hex')},verifyArtifactToolImport:true,receiptPath:R+'/build/finalization_v02.json'};
await fs.mkdir(R+'/versions/v02',{recursive:true});
try {const result=await finalizePresentation(options);console.log(JSON.stringify(result));}
catch(e){console.error(e.message);if(e.stdout)console.error(e.stdout);if(e.stderr)console.error(e.stderr);process.exitCode=1;}
