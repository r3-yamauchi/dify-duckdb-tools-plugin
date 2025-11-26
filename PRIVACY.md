# Privacy Notice

This plugin runs DuckDB queries against user-provided files (local or S3). It does not collect analytics or send data to third parties.

- Inputs: file paths/URIs, SQL, optional parameters, and (for S3) optional AWS credentials. These stay in memory for the duration of the request.
- Processing: files are loaded into DuckDB in-memory; S3 objects are downloaded to a temporary file, then deleted after use.
- Outputs: query results are returned to Dify as JSON and text previews; nothing is persisted by the plugin.
- Credentials: provider-level AWS credentials can be overridden per tool call; they are used only to create the S3 client and are not stored.

If you instruct a tool to read an object from S3, that object remains in your own AWS account; the plugin does not retain copies.
