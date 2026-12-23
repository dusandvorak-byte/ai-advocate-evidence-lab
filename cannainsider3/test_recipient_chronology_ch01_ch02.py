"""Offline exact regression; no network, release, or protected provider access."""
import ast,copy,hashlib,json,subprocess,tempfile,types,unittest
from pathlib import Path
from test_party_correction import CHANGES,IDS,fixture,contract,mod
HERE=Path(__file__).resolve().parent
tx=mod('ch02_transaction',HERE/'recipient-metadata-transaction.py')
DOCUMENT=CHANGES[2]['id']; REF='MSP-898/2026-OP-OSV/16'; KEY=DOCUMENT+'--CZ-MSP'

def revised():
    p={k:copy.deepcopy(CHANGES[2][k]) for k in ('id','issue_date','pdf','sha256','recipients')}
    del p['recipients'][4]['reference']
    return {'documents':[],'recipient_corrections':[p]}

def prior():
    return contract.recipient_corrected_registry({'documents':[],'recipient_corrections':copy.deepcopy(CHANGES)},fixture(),IDS)

class CH02(unittest.TestCase):
    def test_exact_one_cell_and_legacy_preserved(self):
        c=revised();old=prior();new=contract.recipient_corrected_registry(c,old,IDS)
        expected=copy.deepcopy(old);del expected['documents'][2]['justice_slalom']['recipients'][4]['reference']
        self.assertEqual(new,expected)
        self.assertTrue(contract.party_review(CHANGES))
        self.assertEqual(contract.verify_recipient_correction(c,old,new,IDS),'recipient_metadata_only')
        self.assertFalse(contract.party_review(c['recipient_corrections']))
        with self.assertRaises(ValueError):contract.recipient_corrected_registry(c,new,IDS)
        with self.assertRaises(ValueError):contract.recipient_corrected_registry(c,fixture(),IDS)
    def test_tampered_ledger_not_admitted(self):
        for mutate in [lambda p:p['recipients'][4].update(reference=REF),lambda p:p['recipients'][4].pop('basis'),lambda p:p['recipients'][4].update(institution_id='CZ-DD'),lambda p:p['recipients'][0].pop('reference'),lambda p:p.update(sha256='f'*64),lambda p:p.update(issue_date='2026-12-15')]:
            c=revised();mutate(c['recipient_corrections'][0]);self.assertRaises(ValueError,contract.validate_recipient_corrections,c['recipient_corrections'])
    def test_predecessor_and_offscope_fail_closed(self):
        for mutate in [lambda d:d['justice_slalom']['recipients'][4].update(reference='unrelated'),lambda d:d['justice_slalom']['recipients'][0].update(role='copy'),lambda d:d['public'].update(sha256='f'*64),lambda d:d.update(release_excluded=True)]:
            old=prior();mutate(old['documents'][2]);self.assertRaises(ValueError,contract.recipient_corrected_registry,revised(),old,IDS)
        old=prior();new=copy.deepcopy(contract.recipient_corrected_registry(revised(),old,IDS));new['documents'][0]['issue_date']='2026-01-01'
        self.assertRaises(ValueError,contract.verify_recipient_correction,revised(),old,new,IDS)
        self.assertRaises(ValueError,contract.recipient_corrected_registry,revised(),old,IDS-{'CZ-MSP'})
    def test_both_host_readback_exact_delta_and_no_new_rows(self):
        old=prior();c=revised();new=contract.recipient_corrected_registry(c,old,IDS);p=c['recipient_corrections'][0]
        row={'id':KEY,'document_id':DOCUMENT,'recipient_id':'CZ-MSP','recipient_order':4,'recipient_basis':'owner_attestation','role':'simultaneous','date':p['issue_date'],'pdf':p['pdf'][1:],'pdf_sha256':p['sha256'],'projection_only':True,'reference':REF,'number':1}
        slalom={'filings':1,'projection_pending_count':0,'projection_new_rows':1,'rows':[row]}
        target=copy.deepcopy(slalom);target['rows'][0]['reference']=''
        registry=b'unchanged registry';rev='a'*40;version='12345678-1234-1234-1234-123456789abc';snap='b'*64;module='c'*64
        ctx={'canonical_json':tx.encode(old).decode(),'prior_public_canonical_json':tx.encode(old).decode(),'institution_ids':list(IDS),'target_revision':rev,'registry_sha256':tx.sha(registry)}
        release={'version':version,'runtime_revision':rev,'runtime_snapshot_sha256':snap,'scope':'d1-authoritative'}
        def observed(s):return {h:(version,release,registry,tx.encode(new),copy.deepcopy(s)) for h in tx.HOSTS}
        result=tx.verify_no_r2_readback(contract,c,ctx,new,snap,slalom,observed(target),version,module)
        self.assertEqual(result['changed_metadata_records'],1);self.assertEqual(result['r2_writes'],0)
        for mutate in [lambda s:s['rows'][0].update(reference=REF),lambda s:s['rows'][0].pop('recipient_basis'),lambda s:s.update(filings=2),lambda s:s['rows'].append(copy.deepcopy(s['rows'][0])),lambda s:s['rows'][0].update(number=2)]:
            o=observed(target);mutate(o[tx.HOSTS[1]][4]);self.assertRaises(ValueError,tx.verify_no_r2_readback,contract,c,ctx,new,snap,slalom,o,version,module)

class CH01(unittest.TestCase):
    def test_bilingual_exact_actor_not_fuzzy(self):
        m=ast.parse((HERE/'activate-public-mirror.py').read_text())
        def function(name):return next(x for x in m.body if isinstance(x,ast.FunctionDef) and x.name==name)
        def pairs(f):return ast.literal_eval(next(x.value for x in f.body if isinstance(x,ast.Assign) and x.targets[0].id=='pairs'))
        js=pairs(function('install_context_chronology'))[0][1].split('function entry(',1)[0]
        actor=function('install_actor_chronology')
        actor_pairs=pairs(actor)
        # Exercise the actual final actor-v2 replacement of the context function,
        # not the obsolete standalone context generation from before actor-v2.
        expected=0
        for before,after in actor_pairs:
            if before in js:
                self.assertEqual(js.count(before),1)
                js=js.replace(before,after,1);expected+=1
        self.assertEqual(expected,5)
        context=ast.literal_eval(next(x.value for x in actor.body if isinstance(x,ast.AugAssign)))
        js=context.replace('export function','function')+js
        driver=r'''
const assert=require('node:assert/strict');
const catalog=[{id:'CZ-DD',name:'Mgr. Dušan Dvořák',short_name:'Dušan Dvořák',type:'person'},{id:'CZ-MSP',name:'Ministerstvo spravedlnosti',type:'state'},{id:'CZ-ALLIANCE',name:'Aliance',type:'association'},{id:'CZ-EKK',name:'Edukativní konopná klinika',type:'ngo'},{id:'CZ-GFAA',name:'Ganja For All Animals, z. s.',type:'ngo'},{id:'CZ-GF-JK',name:'Gabriela Foltová a Jan Kohout',short_name:'Foltová + Kohout',type:'person'}];
const byInstitution=new Map(catalog.map(x=>[x.id,x])),authority=id=>byInstitution.get(id)?.name;
const record={id:'doc-cz-2026-12-14-msp-stav-ctyr-spz',submission_side:'outgoing_from_user_or_alliance',submission_side_basis:'deterministic_document_type',institution_id:'CZ-MSP',author_cs:'Dušan Dvořák',author_en:'Dušan Dvořák',justice_slalom:{recipients:[{institution_id:'CZ-MSP',role:'primary'}]}};
for(const lang of ['cs','en']){
 const p=d=>chronologyPeople(d,authority,byInstitution,[],lang);
 assert.equal(p(record).sender,'Dušan Dvořák');assert.deepEqual(p(record).institutionalIds.sort(),['CZ-DD','CZ-MSP']);
 assert.equal(p({...record,author_cs:'Mgr. Dušan Dvořák'}).institutionalIds.includes('CZ-DD'),true);
 assert.equal(p({...record,author_cs:'Aliance zastoupená Dušanem Dvořákem',author_en:'Alliance represented by Dušan Dvořák',institution_id:'CZ-ALLIANCE'}).institutionalIds.includes('CZ-DD'),false);
 assert.equal(p({...record,author_cs:'Dušan Dvořák',author_en:'Different author'}).institutionalIds.includes('CZ-DD'),false);
 assert.equal(p({...record,author_cs:'Different author',author_en:'Dušan Dvořák'}).institutionalIds.includes('CZ-DD'),false);
 assert.equal(p({...record,author_cs:null,author_en:'Dušan Dvořák'}).institutionalIds.includes('CZ-DD'),true);
 assert.equal(p({...record,author_cs:'Dušan Dvořák',author_en:'Aliance',submission_side_basis:'owner_authored_document'}).institutionalIds.includes('CZ-DD'),false);
 assert.deepEqual(p({...record,author_cs:'Edukativní konopná klinika, z. s., zastoupená Mgr. Dušanem Dvořákem',author_en:'Educational Cannabis Clinic, represented by Mgr. Dušan Dvořák'}).senderIds,['CZ-EKK']);
 assert.deepEqual(p({...record,author_cs:'Ganja For All Animals, z. s.',author_en:null}).senderIds,['CZ-GFAA']);
 assert.deepEqual(p({...record,author_cs:null,author_en:'Gabriela Foltová and Jan Kohout',institution_id:'CZ-GF-JK'}).senderIds,['CZ-GF-JK']);
 assert.deepEqual(p({...record,author_cs:'Dušan Dvořák',author_en:'Gabriela Foltová and Jan Kohout',institution_id:'CZ-GF-JK'}).senderIds,[]);
 const d='doc-cz-dd-2026-12-14-adventni-podani-os-osz-gibs-pcr', sha='293c7514c1fcb1dd4fd7ed4d2285b51320c5dba4aed3ac32127cfc9390c3b43d';
 for (const ref of [undefined,'']) { const ctx=reviewedPartyContext(d,sha,'CZ-MSP',ref,lang,'owner_attestation'); assert.equal(ctx.reference,''); assert.match(ctx.source,lang==='cs'?/adresát potvrzen autorem/:/addressee confirmed by author/); assert.equal(reviewedPartyContext(d,sha,'CZ-MSP',ref,lang,null),null); }
 assert.equal(reviewedPartyContext(d,sha,'CZ-MSP','arbitrary',lang,'owner_attestation'),null);
 assert.equal(p({...record,author_cs:null,author_en:null}).institutionalIds.includes('CZ-DD'),false);
 assert.equal(p({...record,author_cs:null,author_en:null,submission_side_basis:'owner_authored_document'}).institutionalIds.includes('CZ-DD'),true);
 assert.equal(p({...record,submission_side:'incoming_from_state_or_public_institution'}).institutionalIds.includes('CZ-DD'),false);
 assert.equal(p({...record,recipient_id:'CZ-DD'}).institutionalIds.filter(x=>x==='CZ-DD').length,1);
}
'''
        subprocess.run(['node','-e',js+driver],check=True,timeout=10)

class ActorGenerationReplay(unittest.TestCase):
    def test_exact_predecessor_and_successor_replay(self):
        tree=ast.parse((HERE/'activate-public-mirror.py').read_text())
        fn=lambda name:next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==name)
        actor=fn('install_actor_chronology')
        pairs=lambda name:ast.literal_eval(next(x.value for x in actor.body if isinstance(x,ast.Assign) and x.targets[0].id==name))
        edits=pairs('pairs'); sl=pairs('slalom_pairs')
        keys=[before for i,(before,_) in enumerate(edits) if not any(before in after for _,after in edits[:i])]
        worker="import {projectLiveSlalom,attachProjectedSlalom}\n"+"\n".join(keys)
        projection="\n".join(before for before,_ in sl)
        def require(ok,message):
            if not ok:raise ValueError(message)
        scope=dict(actor_chronology_enabled=lambda _:True,require=require,json=json,
                   sync=types.SimpleNamespace(capsule_contract=contract))
        exec(compile(ast.Module([fn('ch01_ch02_revised_manifest'),actor],type_ignores=[]),'<actor-replay>','exec'),scope)
        before=prior()
        after=contract.recipient_corrected_registry(revised(),before,IDS)
        wrap=lambda raw:json.dumps({'documents':[{'canonical':d} for d in raw['documents']]},ensure_ascii=False).encode()
        # Fingerprints are from the independently retained actor-v2 predecessor
        # and reviewed CH01/02 successor (same synthetic exact replacement seams).
        expected=[('449f8a587bf47d049d97a27bd9bbc105ba74608729949f53fd7c708b63443bdb','888fa332b1dc6ecf4735d0037906092f6752073b960d834115e6f0b1dc37e79d'),
                  ('1ee4930c8e758891105c8c520f4b7808aacbbadfb1a14b16a7ee5f09e64cd297','f447a3f91163772245c10086a70e698d561b0b762d58874b5dd7841b53caf017')]
        select=scope['ch01_ch02_revised_manifest']
        for generation,manifest in enumerate((before,after)):
            self.assertEqual(select(wrap(manifest)),bool(generation))
            with tempfile.TemporaryDirectory() as d:
                folder=Path(d)/'cannainsider3';folder.mkdir()
                w=folder/'unified-preview-worker.mjs';p=folder/'runtime-live-slalom-projection.mjs'
                w.write_text(worker);p.write_text(projection)
                scope['install_actor_chronology'](folder.parent,b'fixture',ch_revised=select(wrap(manifest)))
                self.assertEqual(tuple(hashlib.sha256(f.read_bytes()).hexdigest() for f in (w,p)),expected[generation])
        # Future unrelated append retains generation; no production write bypass.
        future=copy.deepcopy(after);future['documents'].append({'id':'doc-other'})
        self.assertTrue(select(wrap(future)))
        future=copy.deepcopy(after);future['documents'][2]['justice_slalom']['recipients'][4]['reference']='NEW-VERIFIED-REFERENCE'
        self.assertTrue(select(wrap(future)))
        for mutate in [lambda d:d['public'].update(sha256='f'*64),
                       lambda d:d['justice_slalom']['recipients'][4].pop('basis'),
                       lambda d:d['justice_slalom']['recipients'].append(copy.deepcopy(d['justice_slalom']['recipients'][4]))]:
            bad=copy.deepcopy(after);mutate(bad['documents'][2])
            self.assertRaises(ValueError,select,wrap(bad))


if __name__=='__main__':unittest.main()
