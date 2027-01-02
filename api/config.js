const { send } = require('./_lib');

module.exports = (req, res) => {
  send(res, 200, { pass: Boolean(process.env.APP_PASSWORD) });
};
