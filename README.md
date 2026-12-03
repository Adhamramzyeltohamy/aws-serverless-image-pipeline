<div align="center">

<img src="screenshots/rz_sec_logo.jfif" alt="RZ Software Solutions" width="130" />

# ☁️ AWS Serverless Image Processing Pipeline

**Upload once. Get a thumbnail and a branded, watermarked copy back in seconds, with zero servers to manage.**

[![AWS](https://img.shields.io/badge/AWS-Serverless-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Step Functions](https://img.shields.io/badge/AWS-Step%20Functions-E7157B?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/step-functions/)
[![CloudFront](https://img.shields.io/badge/AWS-CloudFront%20CDN-8C4FFF?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/cloudfront/)

![Lambda](https://img.shields.io/badge/Lambda-5%20functions-FF9900?logo=awslambda&logoColor=white)
![S3](https://img.shields.io/badge/S3-2%20buckets-569A31?logo=amazons3&logoColor=white)
![DynamoDB](https://img.shields.io/badge/DynamoDB-on--demand-4053D6?logo=amazondynamodb&logoColor=white)
![SQS](https://img.shields.io/badge/SQS-with%20DLQ-FF4F8B?logo=amazonsqs&logoColor=white)
![Security](https://img.shields.io/badge/Storage-Private%20%2B%20OAC-2ea44f)

[**🚀 Live Demo**](https://dvrpfjohl42p7.cloudfront.net) &nbsp;•&nbsp; [🏗️ Architecture](#️-architecture) &nbsp;•&nbsp; [📸 Proof of execution](#-proof-of-execution) &nbsp;•&nbsp; [⚙️ Deployment](#️-deployment) &nbsp;•&nbsp; [🧪 Testing](#-testing-the-api)

</div>

---

## 📑 Table of contents

- [✨ Highlights](#-highlights)
- [📖 Overview](#-overview)
- [🏗️ Architecture](#️-architecture)
- [🔄 Workflow in detail](#-workflow-in-detail)
- [🧩 Components](#-components)
- [🗃️ Data model](#️-data-model)
- [🧠 Design decisions](#-design-decisions)
- [🔐 Security](#-security)
- [🛡️ Reliability and error handling](#️-reliability-and-error-handling)
- [📸 Proof of execution](#-proof-of-execution)
- [🛠️ Tech stack](#️-tech-stack)
- [🔌 API reference](#-api-reference)
- [📂 Repository structure](#-repository-structure)
- [⚙️ Deployment](#️-deployment)
- [🧪 Testing the API](#-testing-the-api)
- [💰 Cost](#-cost)
- [🧹 Cleanup](#-cleanup)
- [🩺 Troubleshooting](#-troubleshooting)
- [🗺️ Roadmap](#️-roadmap)
- [👨‍💻 Author](#-author)

---

## ✨ Highlights

| | |
|---|---|
| ⚡ **Direct-to-S3 uploads** | Files go straight to S3 through pre-signed URLs, so no payload limits and no compute spent on the upload. |
| 🔀 **Parallel processing** | Thumbnail and watermark are created at the same time inside Step Functions. |
| 📬 **Decoupled ingestion** | S3 events land in SQS first, so traffic spikes never overwhelm the workflow. |
| ♻️ **Self-healing** | Retries, a Dead-Letter Queue, and `Catch` blocks mean a bad image never blocks the rest. |
| 🔒 **Private by default** | Both buckets block public access. CloudFront reads through Origin Access Control only. |
| 🌍 **Global delivery** | Results and the web UI are served from CloudFront edge locations. |
| 📊 **Full traceability** | Every job is tracked in DynamoDB and announced by SNS email. |

## 📖 Overview

This project is an event-driven image processing pipeline built entirely on AWS serverless services. A user uploads a raw JPG or PNG from a web page. The pipeline then:

1. validates the image and records its metadata,
2. creates a `250x250` thumbnail and a watermarked high-resolution copy in parallel,
3. updates the job status and sends an email notification,
4. serves both results worldwide through **Amazon CloudFront**.

Nothing runs when nobody uploads, and nothing needs patching, so the whole system costs close to zero while idle.

## 🏗️ Architecture

![Solution architecture diagram](architecture/aws-serverless-image-pipeline.drawio.png)

<details>
<summary><b>📈 Interactive flow diagram (click to expand)</b></summary>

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

</details>

## 🔄 Workflow in detail

### 1. Secure ingestion

The browser calls `POST /upload-url` on **API Gateway**. A **Lambda** function creates a time-limited, SigV4-signed **S3 pre-signed PUT URL** and returns it together with a generated `image_id`. The browser then uploads the file **directly to the Source Bucket**, so the image never passes through API Gateway or Lambda.

### 2. Event decoupling

When the object lands in S3, an `s3:ObjectCreated` notification publishes a message to an **SQS queue**. If processing fails 3 times, the message moves to a **Dead-Letter Queue** for inspection. The queue smooths out bursts of uploads and keeps ingestion independent from processing.

### 3. Workflow orchestration

An SQS-triggered **Lambda** starts one **Step Functions** execution per image:

| Step | What happens |
|---|---|
| **Validate and extract** | Pillow (from a custom **Lambda Layer**) opens the file, checks its integrity, reads its dimensions and format, and writes a `PROCESSING` record to DynamoDB. |
| **Parallel processing** | **Branch A** resizes the image into a `250x250` thumbnail and stores it under `/thumbnails`. **Branch B** trims, enhances, and composites a transparent brand logo onto the high-resolution image and stores it under `/watermarked`. |
| **Finalize and notify** | The record is set to `COMPLETED` (or `FAILED` through a `Catch` block) and **SNS** sends an email. |

<details>
<summary><b>📈 State machine diagram (click to expand)</b></summary>

```mermaid
flowchart TD
    S([Start]) --> V[Validate and extract metadata]
    V -->|Catch| FAIL[Mark FAILED]
    V --> PAR
    subgraph PAR [Parallel state]
        direction LR
        A[Create thumbnail 250x250]
        B[Apply logo watermark]
    end
    PAR -->|Catch| FAIL
    PAR --> FIN[Mark COMPLETED]
    FIN --> N[Send SNS notification]
    FAIL --> N
    N --> E([End])
```

</details>

<details>
<summary><b>📈 Sequence diagram of one upload (click to expand)</b></summary>

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant API as API Gateway + Lambda
    participant S3 as S3 Source
    participant Q as SQS
    participant SF as Step Functions
    participant D as DynamoDB
    participant O as S3 Destination
    participant CF as CloudFront

    B->>API: POST /upload-url
    API-->>B: image_id + pre-signed URL
    B->>S3: PUT image
    S3->>Q: ObjectCreated event
    Q->>SF: start execution
    SF->>D: write PROCESSING
    par Thumbnail
        SF->>O: save /thumbnails
    and Watermark
        SF->>O: save /watermarked
    end
    SF->>D: update COMPLETED
    SF-->>B: SNS email to owner
    B->>CF: GET /thumbnails and /watermarked
    CF->>O: fetch through OAC
    CF-->>B: processed images
```

</details>

## 🧩 Components

| Component | Type | Trigger | Responsibility |
|---|---|---|---|
| `generate_presigned_url` | Lambda | API Gateway `POST /upload-url` | Creates the `image_id` and a SigV4 pre-signed PUT URL. |
| `sqs_trigger` | Lambda | SQS batch | Reads S3 event messages and starts a Step Functions execution for each image. |
| `validate_metadata` | Lambda + Layer | Step Functions | Verifies the image with Pillow and writes the initial DynamoDB record. |
| `process_image` | Lambda + Layer | Step Functions (parallel) | Builds the thumbnail or the watermarked image, depending on the branch. |
| `finalize_notify` | Lambda | Step Functions | Sets the final status in DynamoDB and publishes the SNS alert. |
| `ImageProcessingWorkflow` | State machine | `sqs_trigger` | Orchestrates the steps above, with retries and `Catch` handling. |
| Source bucket | S3 | Browser upload | Holds raw uploads. Objects expire after 2 days. |
| Destination bucket | S3 | Workflow output | Holds `/thumbnails`, `/watermarked`, and the frontend. Moves to Standard-IA after 30 days. |
| `ImageMetadata` | DynamoDB | Workflow | One item per image, keyed by `image_id`. |

## 🗃️ Data model

**Table:** `ImageMetadata` &nbsp;|&nbsp; **Partition key:** `image_id` (String)

| Attribute | Example | Notes |
|---|---|---|
| `image_id` | `3f2a…c1.jpg` | Primary key, generated by `generate_presigned_url`. |
| `status` | `PROCESSING` → `COMPLETED` / `FAILED` | Updated by `validate_metadata` and `finalize_notify`. |
| dimensions and format | `1920x1080`, `JPEG` | Extracted by Pillow during validation. |
| timestamps | ISO 8601 | Useful for auditing and for TTL if you add it later. |

> [!NOTE]
> The exact attribute names depend on your Lambda code. Adjust this table to match your table's items.

## 🧠 Design decisions

| Decision | Why it matters |
|---|---|
| **Direct-to-S3 uploads** with pre-signed URLs | Skips the API Gateway (10 MB) and Lambda (6 MB) payload limits and lowers cost and latency. |
| **SQS in front of Step Functions** | Absorbs spikes, allows retries, and lets you pause processing without losing uploads. |
| **DLQ after 3 attempts** | Isolates poison-pill messages so one bad file cannot block the queue. |
| **Step Functions instead of chained Lambdas** | Gives a visual execution history, built-in retries, and explicit error paths. |
| **Parallel branches** | Cuts total processing time nearly in half compared to running both tasks one after another. |
| **Lambda Layer for Pillow** | Keeps function packages small and lets the image functions share one dependency. |
| **S3 lifecycle rules** | Raw uploads expire after **2 days**. Processed assets move to **Standard-IA** after **30 days**. |
| **CloudFront + OAC** | Keeps the destination bucket private and still serves content fast worldwide. |

## 🔐 Security

- 🚫 **No public buckets.** Block Public Access is on for both S3 buckets.
- 🔑 **Origin Access Control.** Only the CloudFront distribution can read the destination bucket, through signed requests.
- ⏱️ **Short-lived upload URLs.** A pre-signed URL allows one object key and expires quickly.
- 🧾 **Least-privilege IAM.** Every Lambda and the state machine has its own role with only the actions it needs.
- 🔒 **Encryption.** S3 server-side encryption and TLS on every endpoint.
- 🛑 **Validation before processing.** Files are opened and verified with Pillow, so a renamed non-image never reaches the processing branches.

<details>
<summary><b>🔎 Example permissions per role (click to expand)</b></summary>

| Role | Allowed actions |
|---|---|
| `generate_presigned_url` | `s3:PutObject` on the source bucket |
| `sqs_trigger` | `sqs:ReceiveMessage`, `sqs:DeleteMessage`, `sqs:GetQueueAttributes`, `states:StartExecution` |
| `validate_metadata` | `s3:GetObject` (source), `dynamodb:PutItem` |
| `process_image` | `s3:GetObject` (source), `s3:PutObject` (destination) |
| `finalize_notify` | `dynamodb:UpdateItem`, `sns:Publish` |
| State machine | `lambda:InvokeFunction` on the workflow functions |

</details>

## 🛡️ Reliability and error handling

| Failure | What happens |
|---|---|
| Corrupt or non-image file | Validation fails, the `Catch` block marks the record `FAILED`, and SNS reports it. |
| Transient Lambda or service error | Step Functions retries the task before giving up. |
| Workflow cannot start | SQS redelivers the message. After 3 attempts it moves to the DLQ. |
| One parallel branch fails | The whole execution is marked `FAILED`, so you never get a half-finished result silently. |
| Traffic burst | SQS buffers messages and Lambda scales out gradually. |

## 📸 Proof of execution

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

## 🛠️ Tech stack

| Category | Service / Tool | Purpose |
|---|---|---|
| Compute | AWS Lambda (Python 3.12) and Layers | Serverless execution and a packaged Pillow library |
| Orchestration | AWS Step Functions | Visual state management, parallel branching, error handling |
| Storage and database | Amazon S3, Amazon DynamoDB | Object storage with lifecycle rules, and job metadata tracking |
| Integration | Amazon SQS (+ DLQ), Amazon SNS | Async buffering, retries, and email alerts |
| Networking and CDN | API Gateway, CloudFront (OAC) | REST endpoint and low-latency global delivery |
| Security | AWS IAM | Least-privilege roles for Lambda and Step Functions |
| Imaging | Pillow | Validation, resizing, trimming, enhancing, compositing |
| Frontend | HTML, CSS, vanilla JavaScript | Upload UI with drag and drop and live progress |

## 🔌 API reference

### `POST /upload-url`

Creates a pre-signed upload URL.

**Request**

```json
{ "extension": "jpg" }
```

**Response `200`**

```json
{
  "image_id": "<generated-file-name>",
  "upload_url": "<pre-signed S3 PUT URL>"
}
```

**Then upload the file**

```http
PUT <upload_url>
Content-Type: image/<extension>
```

> [!IMPORTANT]
> The `Content-Type` header on the PUT request must match the one used when the URL was signed, otherwise S3 answers `403 SignatureDoesNotMatch`.

**Processed files**

```text
https://<cloudfront-domain>/thumbnails/<image_id>
https://<cloudfront-domain>/watermarked/<image_id>
```

## 📂 Repository structure

```text
aws-serverless-image-pipeline/
├── architecture/
│   └── aws-serverless-image-pipeline.drawio.png   # Architecture diagram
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

## ⚙️ Deployment

**Prerequisites:** an AWS account, AWS CLI configured (`aws configure`), and Python 3.12 for building the layer.

<details>
<summary><b>1️⃣ Storage and messaging</b></summary>

- Create the **source** and **destination** S3 buckets. Turn on Block Public Access and server-side encryption.
- Add lifecycle rules: expire source objects after **2 days**, and transition destination objects to **Standard-IA** after **30 days**.
- Create the `ImageMetadata` DynamoDB table with partition key `image_id` (String), on-demand capacity.
- Create an SNS topic and add an email subscription. Confirm it from your inbox.
- Create the SQS queue and its DLQ, with `maxReceiveCount = 3`.
- Add an S3 event notification (`ObjectCreated`) from the source bucket to the queue.

</details>

<details>
<summary><b>2️⃣ Lambda Layer (Pillow)</b></summary>

```bash
pip install pillow \
  --platform manylinux2014_x86_64 \
  --target python/ \
  --python-version 3.12 \
  --only-binary=:all:

zip -r pillow-layer.zip python

aws lambda publish-layer-version \
  --layer-name pillow-py312 \
  --zip-file fileb://pillow-layer.zip \
  --compatible-runtimes python3.12
```

</details>

<details>
<summary><b>3️⃣ Lambda functions and state machine</b></summary>

- Deploy the 5 functions from `lambdas/` with Python 3.12, each with its own least-privilege role.
- Attach the Pillow layer to `validate_metadata` and `process_image`.
- Set the environment variables each function needs (bucket names, table name, topic ARN, state machine ARN).
- Create the `ImageProcessingWorkflow` state machine from `step-functions/state_machine.asl.json`.
- Set `sqs_trigger` to read from the queue.

</details>

<details>
<summary><b>4️⃣ API Gateway and CloudFront</b></summary>

- Create an HTTP API with `POST /upload-url` connected to `generate_presigned_url`. Enable CORS for your CloudFront domain.
- Create a CloudFront distribution in front of the destination bucket with **Origin Access Control**, and apply the generated bucket policy.
- Set the default root object to `index.html`.

</details>

<details>
<summary><b>5️⃣ Frontend</b></summary>

Set `API_URL` and `CF_URL` at the top of the script in `frontend/index.html`, then upload it:

```bash
aws s3 cp frontend/index.html s3://<destination-bucket>/index.html \
  --content-type "text/html"
```

If you update it later, invalidate the cached copy:

```bash
aws cloudfront create-invalidation --distribution-id <ID> --paths "/index.html"
```

</details>

## 🧪 Testing the API

```bash
# 1. Ask for an upload URL
curl -s -X POST "$API_URL" \
  -H "Content-Type: application/json" \
  -d '{"extension":"jpg"}'

# 2. Upload the file (use the upload_url from step 1)
curl -X PUT "$UPLOAD_URL" \
  -H "Content-Type: image/jpg" \
  --data-binary @photo.jpg

# 3. After a few seconds, fetch the results
curl -I "https://<cloudfront-domain>/thumbnails/<image_id>"
curl -I "https://<cloudfront-domain>/watermarked/<image_id>"
```

You can also open the **Step Functions** console to watch the execution, and check the `ImageMetadata` table for the `COMPLETED` item.

## 💰 Cost

Every service in this design is pay-per-use, with no idle servers:

| Service | Billing model |
|---|---|
| Lambda | Per request and per millisecond of execution |
| Step Functions | Per state transition (Standard workflows) |
| SQS, SNS | Per request / per message |
| DynamoDB | On-demand, per read and write |
| S3 | Per GB stored and per request, reduced by lifecycle rules |
| CloudFront, API Gateway | Per request and per GB transferred |

For a demo or portfolio project, usage typically stays inside the AWS Free Tier. Check current pricing on the AWS pricing pages.

## 🧹 Cleanup

To avoid charges, delete resources in this order: CloudFront distribution, state machine, Lambda functions and layer, API Gateway API, SQS queues, SNS topic, DynamoDB table, and finally empty and delete both S3 buckets.

## 🩺 Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `403 SignatureDoesNotMatch` on upload | `Content-Type` on the PUT differs from the signed one | Send the same `Content-Type` that the Lambda signed. |
| Browser CORS error | CORS missing on API Gateway or on the source bucket | Enable CORS for your domain on both. |
| Result images return `403` from CloudFront | OAC bucket policy missing or wrong | Re-apply the policy that CloudFront generated. |
| Images appear after a long delay | Cold start or queue backlog | Check the Step Functions execution and the SQS queue depth. |
| Nothing happens after upload | S3 event not wired to SQS | Check the bucket's event notification and the queue's access policy. |
| Messages pile up in the DLQ | Repeated failure in `sqs_trigger` | Open the DLQ message and the Lambda logs in CloudWatch. |
| Old page still shows after an update | CloudFront cache | Create an invalidation for `/index.html`. |

## 🗺️ Roadmap

- [x] Direct-to-S3 uploads with pre-signed URLs
- [x] SQS buffering with a Dead-Letter Queue
- [x] Parallel thumbnail and watermark processing
- [x] Private storage served through CloudFront OAC
- [x] Email notifications through SNS
- [ ] Status endpoint that reads DynamoDB, so the UI stops polling CloudFront
- [ ] Infrastructure as code (AWS SAM, CDK, or Terraform)
- [ ] AWS WAF and rate limiting on the upload endpoint
- [ ] More output sizes and formats such as WebP
- [ ] CI/CD pipeline with GitHub Actions

## 👨‍💻 Author

<div align="center">

**Adham Ramzy**
Cloud and Cybersecurity Engineer

[![GitHub](https://img.shields.io/badge/GitHub-Adhamramzyeltohamy-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Adhamramzyeltohamy)

⭐ If this project helped you, consider giving it a star.

</div>
