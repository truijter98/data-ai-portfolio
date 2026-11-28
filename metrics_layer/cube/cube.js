const GROUPS = ["finance", "leadership", "gtm", "product", "regional_sales"];

module.exports = {
  contextToGroups: ({ securityContext }) => (securityContext && securityContext.groups) || [],

  checkSqlAuth: (req, user) => {
    if (!GROUPS.includes(user)) {
      throw new Error("Unknown user");
    }
    return {
      password: process.env.CUBEJS_SQL_PASSWORD,
      securityContext: { groups: [user], country: process.env.CUBEJS_SQL_COUNTRY || null },
    };
  },
};
