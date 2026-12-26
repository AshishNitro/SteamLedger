type Answer = (request: Request) => Promise<Response>;

/** The API client keeps the fetch function that it finds when it loads, so each test changes the answer behind it. */
export const network: { answer: Answer } = {
  answer: async (request) => {
    throw new Error(`No test server for ${request.url}`);
  },
};
