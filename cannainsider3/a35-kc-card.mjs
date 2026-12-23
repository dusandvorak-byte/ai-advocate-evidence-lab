/** A35: only the legacy Godot heading on the two church home pages.
 * Receipts and /snapshot/ remain untouched; server Godot renders live data.
 */
const links = Object.freeze({
 cs: '<h3><a href="/explorer/?view=godot&amp;lang=cs">Státu lásky čas: ověřený přehled</a></h3>',
 en: '<h3><a href="/explorer/?view=godot&amp;lang=en">State Love Time: verified overview</a></h3>',
});
const scope = Object.freeze({
 '/kc/':'cs','/kc/index.html':'cs','/kc/en.html':'en',
 '/web/kc/':'cs','/web/kc/index.html':'cs','/web/kc/en.html':'en',
});
const label = '<article><span>GODOT ONLINE</span>';
const old = Object.freeze({
 cs: label + '<h3>197 státních a veřejných listin</h3></article>',
 en: label + '<h3>197 state and public-institution records</h3></article>',
});
export function countFreeChurchGodotCard(html,path){
 if(!Object.hasOwn(scope,path))return html;
 const lang=scope[path], expected=old[lang];
 const at=html.indexOf(expected);
 // Do not touch unrelated content or a future already corrected design.
 if(at===-1)return html;
 if(html.indexOf(expected, at+expected.length)!==-1)throw Error('Ambiguous historical Godot card');
 return html.slice(0,at)+label+links[lang]+'</article>'+html.slice(at+expected.length);
}
