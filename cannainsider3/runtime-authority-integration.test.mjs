import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './unified-preview-worker.mjs';

test('empty D1 snapshot controls both public registries',async()=>{
  let reads=0;
  const env={
    DB:{
      prepare(sql){
        return {all:async()=>{
          if(sql.includes('FROM runtime_pointer')){
            reads++;
            return {results:[{
              revision:'a'.repeat(40),
              snapshot_sha256:'b'.repeat(64),
              canonical_json:JSON.stringify({documents:[]}),
              slalom_json:JSON.stringify({
                schema_version:'1.0',
                filings:0,
                rows:[],
                native_new_rows:0,
                native_row_ids:[]
              }),
              document_count:0
            }]};
          }
          if(sql.includes('FROM publications')){
            return {results:[]};
          }
          throw Error('Unexpected SQL: '+sql);
        }};
      }
    },
    ASSETS:{
      fetch:async req=>{
        if(new URL(req.url).pathname==='/data/institutions.json'){
          return Response.json({institutions:[]});
        }
        return new Response(null,{status:404});
      }
    }
  };

  for(const path of [
    '/api/registry',
    '/data/documents-2026.json',
    '/web/data/documents-2026.json',
    '/data/justice-slalom.json',
    '/chronology/?lang=cs',
    '/chronology/?lang=en'
  ]){
    const before=reads;
    const response=await worker.fetch(
      new Request('https://sandbox.test'+path),env
    );

    assert.equal(response.status,200,path);
    assert.equal(reads-before,1,'Snapshot reads: '+path);

    if(path.includes('/chronology/')){
      const html=await response.text();
      assert.match(html,/0 (records|položek)/);
    }else{
      const data=await response.json();
      if(path.includes('justice-slalom')){
        assert.equal(data.rows.length,0);
      }else{
        assert.equal(data.documents.length,0);
      }
    }
  }
});


test('publication and rollback follow the active D1 snapshot',async()=>{
  const hash='a'.repeat(64);
  const native={
    id:'doc-authority-test',
    url_path:'/documents/authority-test.pdf',
    sha256:hash,
    timeline_date:'2026-12-19',
    title_cs:'Test autority D1',
    title_en:'D1 authority test'
  };

  const doc={
    id:native.id,
    user_title:native.title_cs,
    title_en:native.title_en,
    issue_date:native.timeline_date,
    timeline_date:native.timeline_date,
    submission_side:'unclassified',
    document_type:'other',
    institution_id:null,
    case_ids:[],
    topics:[],
    relations:[],
    public:{
      pdf:native.url_path.slice(1),
      sha256:hash,
      verification_status:'native_publication_registry'
    }
  };

  let active=false;
  let reads=0;

  const env={
    DB:{
      prepare(sql){
        return {all:async()=>{
          if(sql.includes('FROM runtime_pointer')){
            reads++;
            const current=active;
            return {results:[{
              revision:(current?'c':'a').repeat(40),
              snapshot_sha256:(current?'d':'b').repeat(64),
              canonical_json:JSON.stringify({
                documents:current?[doc]:[]
              }),
              slalom_json:JSON.stringify({
                schema_version:'1.0',
                filings:0,
                rows:[],
                native_new_rows:0,
                native_row_ids:[]
              }),
              document_count:current?1:0
            }]};
          }
          if(sql.includes('FROM publications')){
            return {results:[native]};
          }
          throw Error('Unexpected SQL: '+sql);
        }};
      }
    },
    ASSETS:{
      fetch:async req=>{
        if(new URL(req.url).pathname==='/data/institutions.json'){
          return Response.json({institutions:[]});
        }
        return new Response(null,{status:404});
      }
    }
  };

  for(const state of [false,true,false]){
    active=state;
    for(const path of [
      '/api/registry',
      '/data/documents-2026.json',
      '/web/data/documents-2026.json',
      '/chronology/?lang=cs',
      '/chronology/?lang=en'
    ]){
      const before=reads;
      const response=await worker.fetch(
        new Request('https://sandbox.test'+path),env
      );

      assert.equal(response.status,200,path);
      assert.equal(reads-before,1);

      if(path.includes('/chronology/')){
        const html=await response.text();
        assert.match(html,new RegExp(
          (state?'1':'0')+' (records|položek)'
        ));
        assert.equal(
          html.includes('/documents/authority-test.pdf'),
          state
        );
      }else{
        const data=await response.json();
        assert.equal(data.documents.length,state?1:0);

        if(state){
          assert.equal(data.documents[0].id,native.id);
          assert.equal(
            data.documents[0].public?.sha256 ??
            data.documents[0].sha256,
            hash
          );
        }
      }
    }
  }
});


test('healthy D1 Slalom projection does not use fallback',async()=>{
  const warnings=[];
  const originalWarn=console.warn;
  let reads=0;

  const snapshot={
    revision:'a'.repeat(40),
    snapshot_sha256:'b'.repeat(64),
    canonical_json:JSON.stringify({documents:[]}),
    slalom_json:JSON.stringify({
      schema_version:'1.0',
      filings:0,
      rows:[],
      native_new_rows:0,
      native_row_ids:[]
    }),
    document_count:0
  };

  const env={
    DB:{
      prepare(sql){
        return {all:async()=>{
          if(sql.includes('FROM runtime_pointer')){
            reads++;
            return {results:[snapshot]};
          }
          if(sql.includes('FROM publications')){
            return {results:[]};
          }
          throw Error('Unexpected SQL: '+sql);
        }};
      }
    },
    ASSETS:{
      fetch:async req=>{
        if(new URL(req.url).pathname==='/data/institutions.json'){
          return Response.json({institutions:[]});
        }
        return new Response(null,{status:404});
      }
    }
  };

  try{
    console.warn=(...args)=>warnings.push(args.join(' '));

    for(const path of [
      '/data/justice-slalom.json',
      '/web/data/justice-slalom.json'
    ]){
      const before=reads;
      const response=await worker.fetch(
        new Request('https://sandbox.test'+path),env
      );

      assert.equal(response.status,200,path);
      const data=await response.json();

      assert.equal(data.filings,0);
      assert.equal(data.rows.length,0);
      assert.equal(reads-before,1);
    }

    assert.deepEqual(warnings,[]);
  }finally{
    console.warn=originalWarn;
  }
});
