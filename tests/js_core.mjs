/** JSON stdin bridge for Python/Web parity tests; requires Node.js, no npm dependencies. */
import { readFileSync } from 'node:fs';
import { parse, rowOf, merge, subtract, intersect } from '../web/src/ip.js';

const input = JSON.parse(readFileSync(0, 'utf8'));
const result = process.argv[2] === 'sets'
  ? input.map(groups => {
      const [a, b] = groups.map(group => group.map(item => ({
        v: item.v, start: BigInt(item.start), end: BigInt(item.end),
      })));
      return [merge([...a, ...b]), subtract(a, b), intersect(a, b)];
    })
  : input.map(text => {
      try { return { row: rowOf(parse(text)) }; }
      catch (error) { return { error: error.message }; }
    });
process.stdout.write(JSON.stringify(result, (_, value) => typeof value === 'bigint' ? String(value) : value));
