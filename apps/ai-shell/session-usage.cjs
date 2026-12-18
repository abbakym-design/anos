'use strict';

function createSessionUsage() {
  const totals = {
    requests: 0, partialCost: 0, partialTokens: 0, pricedRequests: 0,
    costUSD: 0, input: 0, output: 0, reasoning: 0, cacheRead: 0, cacheWrite: 0,
  };
  let limitUSD = null;
  return {
    add(usage, completed) {
      if (!usage) return;
      totals.requests++;
      if (usage.costSteps) totals.pricedRequests++;
      if (!completed || !usage.steps || usage.costSteps < usage.steps) totals.partialCost++;
      if (!completed || !usage.steps || usage.tokenSteps < usage.steps) totals.partialTokens++;
      for (const key of ['costUSD', 'input', 'output', 'reasoning', 'cacheRead', 'cacheWrite']) {
        totals[key] += usage[key];
      }
    },
    setLimit(value) {
      if (value !== null && (typeof value !== 'number' || !Number.isFinite(value) || value <= 0 || value > 10000)) return false;
      limitUSD = value;
      return true;
    },
    snapshot() {
      return { ...totals, limitUSD, limitReached: limitUSD !== null && totals.costUSD >= limitUSD };
    },
  };
}

module.exports = { createSessionUsage };
