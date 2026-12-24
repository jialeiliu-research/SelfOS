import json
import shutil
import subprocess

from selfos.web.rendering.resources import frontend_text


def test_bounded_private_view_cache(tmp_path):
    program = r'''
const assert=require('node:assert/strict');
global.window=global;
class Body {
 constructor(text,password='secret'){this.text=text;this.password={value:password,removeAttribute(){this.attribute=null;},attribute:password};}
 cloneNode(){return new Body(this.text,this.password.value);}
 querySelectorAll(){return [this.password];}
 get outerHTML(){return this.text+this.password.value;}
}
eval(SOURCE);
const cache=selfosViewCache.create({maxBytes:100});
const a='a'.repeat(64),b='b'.repeat(64),c='c'.repeat(64);
const body=new Body('home');
assert.equal(cache.capture({path:'/',session:a,revision:b,body,title:'Home',scroll:12}),true);
body.text='changed';
let first=cache.restore('/',a,b);
assert.equal(first.body.text,'home');assert.equal(first.body.password.value,'');
assert.equal(first.body.password.attribute,null);assert.equal(first.scroll,12);
first.body.text='mutated';assert.equal(cache.restore('/',a,b).body.text,'home');
assert.equal(cache.capture({path:'/life',session:a,revision:b,body:new Body('life')}),true);
assert.equal(cache.size,2);
assert.equal(cache.restore('/',a,c),null);assert.equal(cache.size,0);
cache.capture({path:'/',session:a,revision:b,body});
assert.equal(cache.restore('/',c,b),null);assert.equal(cache.size,0);
assert.equal(cache.capture({path:'/login',session:a,revision:b,body}),false);
assert.equal(cache.capture({path:'/',session:'bad',revision:b,body}),false);
cache.capture({path:'/',session:a,revision:b,body});
assert.equal(cache.capture({path:'/life',session:a,revision:b,body:new Body('x'.repeat(101))}),false);
assert.equal(cache.size,0);
const small=selfosViewCache.create({maxBytes:7});
small.capture({path:'/',session:a,revision:b,body:new Body('home')});
small.capture({path:'/life',session:a,revision:b,body:new Body('life')});
assert.equal(small.size,1);assert.equal(small.restore('/',a,b),null);
small.clear();assert.equal(small.size,0);
console.log('view cache passed');
'''
    path = tmp_path / 'view-cache.cjs'
    path.write_text(program.replace('SOURCE', json.dumps(frontend_text('scripts/view-cache.js'))), encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
