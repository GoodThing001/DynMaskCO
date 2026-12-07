import fs from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {constants} from 'node:fs';
fs.link=(source,destination)=>fs.copyFile(source,destination,constants.COPYFILE_EXCL);
const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies';
process.env.RUNTIME_NODE_MODULES=runtime+'/node/node_modules';
const skill='C:/Users/mmc/.codex/plugins/cache/openai-primary-runtime/presentations/26.1119.11507/skills/presentations';
const dir='D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/presentation_20261120';
const {finalizePresentation}=await import(pathToFileURL(skill+'/container_tools/artifact_tool_utils.mjs').href);
const m=JSON.parse(await fs.readFile(dir+'/build/slide_manifest_compact.json','utf8'));
const result=await finalizePresentation({
 workspaceDir:dir,candidatePath:dir+'/build/candidate_compact_final_complete.pptx',
 finalPath:dir+'/output/MASKCO_静态冷链模型汇报_20页完整版_20261120.pptx',
 pythonExecutable:runtime+'/python/python.exe',
 integrityValidatorPath:skill+'/container_tools/inspect_presentation_package_integrity.py',
 layoutValidatorPath:skill+'/container_tools/inspect_presentation_layout_geometry.py',
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry','--validate-heading-fit',...m.tableOwners.flatMap(n=>['--require-native-table-slide',String(n)])],
 requiredNativeTableOwnerSlides:m.tableOwners,requiredNativeChartOwnerSlides:m.chartOwners,
 materializeLiteralChartWorkbooks:false,verifyArtifactToolImport:true,
 receiptPath:dir+'/build/final_compact_delivery_ready.validation.json'
});
console.log(JSON.stringify({package:result.packageIntegrity,layout:result.presentationLayout,import:result.firstPartyImport}));
