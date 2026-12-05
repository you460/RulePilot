import test from 'node:test';
import assert from 'node:assert/strict';
import {parseHash} from '../src/navigation.js';
test('plugin configuration and durable batch links',()=>{
  const id='ade3eeef-059c-45a4-8b60-69ce24c01234';
  assert.deepEqual(parseHash('#/plugins'),{page:'plugins'});
  assert.deepEqual(parseHash('#/plugins/'+id),{page:'plugins',id});
  assert.equal(parseHash('#/plugins/../other').page,'not-found');
});
