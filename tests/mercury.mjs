// SPDX-License-Identifier: GPL-3.0-or-later
// Optional live interoperability test. Pass a path to an authorized local copy
// of Mercury's MCP client. No credentials or requests to model providers.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {pathToFileURL, fileURLToPath} from 'node:url';
import path from 'node:path';
import os from 'node:os';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {setTimeout as delay} from 'node:timers/promises';

const { MCP } = await import(pathToFileURL(path.resolve(process.argv[2])));
const studio = fileURLToPath(new URL('../', import.meta.url));
const home = fs.mkdtempSync(path.join(os.tmpdir(), 'prisma-test-'));
const bridge = path.join(studio,'scripts/startup/bl_app_templates_system/Andromeda_Prisma/bridge/prisma.mjs');
const client = new MCP();
const proc = spawn(process.env.BLENDER || 'blender',
  ['--background','--factory-startup','-noaudio','--disable-autoexec','--python-exit-code','17',
   '--python',path.join(studio,'tests/blender_host.py')],
  {env:{...process.env, PRISMA_HOME:home}, stdio:['ignore','pipe','inherit']});
const finish = once(proc,'exit');
proc.stdout.pipe(process.stdout);
const call = async (op,args={})=>{
  const answer=await client.llamar('mcp__prisma__prisma_'+op,args);
  assert.equal(answer.ok,true,answer.contenido || answer.error);
  return JSON.parse(answer.contenido);
};
try {
  for(let n=0;n<400 && !fs.existsSync(path.join(home,'mcp/llave.json')) && proc.exitCode===null;n++) await delay(50);
  const [state]=await client.conectar({prisma:{command:process.execPath,args:[bridge],env:{PRISMA_HOME:home}}});
  assert.equal(state.error,'');
  assert.ok(state.herramientas.includes('prisma_scene'));
  assert.ok(!state.herramientas.some(t=>/apply|accept|exec|eval|python|save/.test(t)));
  const scene=await call('scene');
  assert.equal(scene.total,3);
  assert.equal((await call('audit',{name:'Cube'})).vertices,8);
  const plan={base:scene.base,title:'Prueba de órbita',steps:[
    {op:'primitive',shape:'torus',name:'Anillo',size:4},
    {op:'surface',object:'Anillo',color:'#ffe798',metallic:.85},
  ]};
  const ticket=await call('propose',plan);
  assert.equal(ticket.state,'pending');
  assert.equal((await call('scene')).total,3);
  fs.writeFileSync(path.join(home,'approve'),'test');
  let reply;
  for(let n=0;n<60;n++){
    await delay(70);
    reply=await call('status',{id:ticket.id});
    if(reply.state==='accepted')break;
  }
  assert.equal(reply.state,'accepted');
  assert.equal((await call('scene')).total,4);
  assert.equal((await call('inspect',{name:'Anillo'})).color,'#ffe798');
  const stale=await client.llamar('mcp__prisma__prisma_propose',plan);
  assert.equal(stale.ok,false);
  console.log('Mercury OK', state.herramientas, reply.take);
} finally {
  await client.cerrar();
  fs.writeFileSync(path.join(home,'stop'),'');
  const [code]=await finish;
  assert.equal(code,0);
  assert.ok(!fs.existsSync(path.join(home,'mcp/llave.json')));
  fs.rmSync(home,{recursive:true,force:true});
}
