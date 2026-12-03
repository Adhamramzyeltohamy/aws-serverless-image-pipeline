<div align="center">

<img src="screenshots/rz_sec_logo.jfif" alt="RZ Software Solutions" width="120" />

# AWS Serverless Image Processing Pipeline

**Upload once. Get a thumbnail and a branded, watermarked copy back in seconds, with no servers to manage.**

[![AWS](https://img.shields.io/badge/AWS-Serverless-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Step Functions](https://img.shields.io/badge/AWS-Step%20Functions-E7157B?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/step-functions/)
[![CloudFront](https://img.shields.io/badge/AWS-CloudFront%20CDN-8C4FFF?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/cloudfront/)

[**Live Demo**](https://dvrpfjohl42p7.cloudfront.net) · [Architecture](#architecture) · [Proof of execution](#proof-of-execution) · [Deployment](#deployment)

</div>

---

## Overview

An event-driven, fault-tolerant image processing pipeline built entirely on AWS serverless services. Users upload raw images directly to S3 through **pre-signed URLs**. That upload triggers an asynchronous workflow, orchestrated by **AWS Step Functions**, that:

1. validates the image and records its metadata,
2. generates a `250x250` thumbnail and a watermarked high-resolution copy **in parallel**,
3. updates the job status and sends an email notification,
4. serves the results worldwide through **Amazon CloudFront**.

## Architecture

![Solution architecture diagram](architecture/aws-serverless-image-pipeline.drawio.png)

```mermaid
flowchart LR
    U([User / Browser]) -->|1. POST /upload-url| APIGW[API Gateway]
    APIGW --> L1[Lambda<br/>generate_presigned_url]
    L1 -.->|pre-signed URL| U
    U -->|2. PUT image| S3S[(S3 Source Bucket)]
    S3S -->|ObjectCreated| SQS[[SQS Queue]]
    SQS -.->|after 3 failures| DLQ[[Dead-Letter Queue]]
    SQS --> L2[Lambda<br/>sqs_trigger]
    L2 --> SFN{{Step Functions}}
    SFN --> V[Lambda<br/>validate_metadata]
    V --> DDB[(DynamoDB)]
    V --> P1[Branch A<br/>Thumbnail 250x250]
    V --> P2[Branch B<br/>Watermark]
    P1 --> S3D[(S3 Destination Bucket)]
    P2 --> S3D
    P1 --> F[Lambda<br/>finalize_notify]
    P2 --> F
    F --> DDB
    F --> SNS[SNS Email]
    S3D -->|OAC| CF[CloudFront]
    CF --> U
```

### End-to-end workflow

1. **Secure ingestion.** The client asks **API Gateway** for a temporary upload URL. A **Lambda** function returns an S3 pre-signed URL (SigV4), and the client uploads the image straight to the **S3 Source Bucket**.
2. **Event decoupling.** An `s3:ObjectCreated` notification puts a message on an **Amazon SQS** queue. After 3 failed attempts a message moves to a **Dead-Letter Queue**. The queue absorbs traffic spikes and separates ingestion from processing.
3. **Workflow orchestration.** An SQS-triggered **Lambda** starts a **Step Functions** execution:
   - **Validate and extract:** checks image integrity with **Pillow** (from a custom **Lambda Layer**), reads dimensions and format, and writes a `PROCESSING` record to **DynamoDB**.
   - **Parallel processing:** two branches run at the same time.
     - *Branch A* resizes the image into a `250x250` thumbnail (`/thumbnails`).
     - *Branch B* trims, enhances, and composites a transparent brand logo onto the high-resolution image (`/watermarked`).
   - **Finalize and notify:** sets the record to `COMPLETED` (or `FAILED` through `Catch` blocks) and sends a notification through **Amazon SNS**.
4. **Global delivery.** **CloudFront** serves the processed images and the web frontend. The private **S3 Destination Bucket** is reachable only through **Origin Access Control (OAC)**.

## Key design decisions

| Decision | Why it matters |
|---|---|
| **Direct-to-S3 uploads** with pre-signed URLs | Skips API Gateway (10 MB) and Lambda (6 MB) payload limits, and lowers compute cost and latency. |
| **SQS + DLQ + Step Functions `Catch`** | No data loss when a downstream step fails. Poison-pill messages are isolated for inspection. |
| **Parallel branches** | Thumbnail and watermark run concurrently, which cuts total processing time nearly in half. |
| **S3 lifecycle rules** | Source bucket objects expire after **2 days**. Destination objects move to **S3 Standard-IA** after **30 days**. |
| **Zero-trust storage** | Both buckets block all public access. CloudFront reads the destination bucket only through signed OAC requests. |
| **Least-privilege IAM** | Each Lambda and the state machine has its own scoped execution role. |

## Proof of execution

Each step of the pipeline, with what it does and what it looks like when it runs.

### 1. Web interface: before upload

The Image Studio frontend is a single static page served from CloudFront. The user picks a JPG or PNG, and the page asks API Gateway for a pre-signed URL and uploads the file straight to S3.

![Web UI before upload](screenshots/web%20befor.jpeg)

### 2. Web interface: after processing

When the workflow finishes, the page loads both results from CloudFront: the `250x250` thumbnail and the watermarked high-resolution copy, side by side.

![Web UI after processing](screenshots/web%20after.jpeg)

### 3. Step Functions: parallel execution

The state machine validates the image, then runs the thumbnail branch and the watermark branch at the same time. Both branches rejoin before the final step, which updates DynamoDB and sends the notification. A green execution means every state succeeded.

![Step Functions execution](screenshots/step%20function.jpeg)

### 4. SNS email notification

At the end of the workflow, SNS emails the result of the job, so the owner knows when an image is `COMPLETED` (or `FAILED`) without opening the console.

![SNS email notification](screenshots/emailjpeg.jpeg)

---

## Tech stack

| Category | Service / Tool | Purpose |
|---|---|---|
| Compute | AWS Lambda (Python 3.12) and Layers | Serverless execution and a packaged Pillow library |
| Orchestration | AWS Step Functions | Visual state management, parallel branching, error handling |
| Storage and database | Amazon S3, Amazon DynamoDB | Object storage with lifecycle rules, and job metadata tracking |
| Integration | Amazon SQS (+ DLQ), Amazon SNS | Async buffering, retries, and email alerts |
| Networking and CDN | API Gateway, CloudFront (OAC) | REST endpoint and low-latency global delivery |
| Security | AWS IAM | Least-privilege roles for Lambda and Step Functions |

## API

**`POST /upload-url`**

Request body:

```json
{ "extension": "jpg" }
```

Response:

```json
{
  "image_id": "<generated-file-name>",
  "upload_url": "<pre-signed S3 PUT URL>"
}
```

After uploading with `PUT upload_url`, the processed files appear at:

```
https://<cloudfront-domain>/thumbnails/<image_id>
https://<cloudfront-domain>/watermarked/<image_id>
```

## Repository structure

```text
aws-serverless-image-pipeline/
├── architecture/
│   ├── architecture-diagram.png      # High-resolution AWS architecture diagram
│   └── architecture-diagram.drawio   # Editable Draw.io source
├── frontend/
│   └── index.html                    # Image Studio web UI, hosted via CloudFront
├── lambdas/
│   ├── generate_presigned_url/       # Creates SigV4 S3 pre-signed PUT URLs
│   ├── sqs_trigger/                  # Reads SQS batches and starts Step Functions
│   ├── validate_metadata/            # Verifies the image and logs metadata to DynamoDB
│   ├── process_image/                # Thumbnail and logo watermark processor
│   └── finalize_notify/              # Updates DynamoDB status and publishes SNS alert
├── layers/
│   └── requirements.txt              # Pillow dependency for the Lambda Layer
├── step-functions/
│   └── state_machine.asl.json        # Amazon States Language workflow definition
├── screenshots/                      # Execution proofs (Step Functions, email, UI)
└── README.md
```

## Deployment

1. **Storage and messaging.** Create the source and destination S3 buckets with lifecycle rules, the `ImageMetadata` DynamoDB table (partition key `image_id`), an SNS topic with an email subscription, and the SQS queue with its DLQ.
2. **Lambda Layer.** Package Pillow (`manylinux2014_x86_64`, Python 3.12) and publish it as a custom layer:
   ```bash
   pip install pillow --platform manylinux2014_x86_64 --target python/ \
     --python-version 3.12 --only-binary=:all:
   zip -r pillow-layer.zip python
   ```
3. **Compute and orchestration.** Deploy the 5 Lambda functions with least-privilege IAM roles, then create the `ImageProcessingWorkflow` state machine from `step-functions/state_machine.asl.json`.
4. **API and CDN.** Create an HTTP API in API Gateway (`POST /upload-url`) with CORS enabled. Deploy a CloudFront distribution in front of the destination bucket, secured with S3 Origin Access Control.
5. **Frontend.** Set `API_URL` and `CF_URL` in `frontend/index.html`, then upload it:
   ```bash
   aws s3 cp frontend/index.html s3://<destination-bucket>/index.html --content-type "text/html"
   ```

## Possible improvements

- Replace the CloudFront polling in the UI with a status endpoint that reads the DynamoDB record.
- Infrastructure as code (AWS SAM, CDK, or Terraform) for one-command deployment.
- Add a WAF and rate limiting on the upload endpoint.
- Support more output sizes and formats such as WebP.

## Author

**Adham Ramzy**
Cloud and Cybersecurity Engineer

[GitHub](https://github.com/Adhamramzyeltohamy)
