#!/bin/bash
# One-time AWS IAM setup for Polaris Iceberg integration.
# Creates polaris-iceberg-role (S3 access) and polaris-user (AssumeRole).
# Outputs credentials to put in ops/.env as POLARIS_AWS_ACCESS_KEY_ID / POLARIS_AWS_SECRET_ACCESS_KEY.

set -e

AWS_PROFILE="sam"
AWS_REGION="ap-south-2"
S3_BUCKET="saumitras01dev01"
S3_PATH="evallakehouse"
ROLE_NAME="polaris-iceberg-role"
USER_NAME="polaris-user"

ACCOUNT_ID=$(aws sts get-caller-identity --profile $AWS_PROFILE --query Account --output text)
echo "Account ID: $ACCOUNT_ID"

cat > /tmp/s3-policy.json << EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["s3:GetObject","s3:PutObject","s3:DeleteObject","s3:ListBucket","s3:GetBucketLocation"],
    "Resource": [
      "arn:aws:s3:::${S3_BUCKET}/${S3_PATH}/*",
      "arn:aws:s3:::${S3_BUCKET}"
    ]
  }]
}
EOF

cat > /tmp/trust-policy.json << EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"},
    {"Effect":"Allow","Principal":{"AWS":"arn:aws:iam::${ACCOUNT_ID}:user/${USER_NAME}"},"Action":"sts:AssumeRole"}
  ]
}
EOF

cat > /tmp/assume-role-policy.json << EOF
{
  "Version": "2012-10-17",
  "Statement": [{"Effect":"Allow","Action":"sts:AssumeRole","Resource":"arn:aws:iam::${ACCOUNT_ID}:role/${ROLE_NAME}"}]
}
EOF

# Role
if aws iam get-role --profile $AWS_PROFILE --role-name $ROLE_NAME &>/dev/null; then
    aws iam update-assume-role-policy --profile $AWS_PROFILE --role-name $ROLE_NAME --policy-document file:///tmp/trust-policy.json
    echo "✓ Role trust policy updated"
else
    aws iam create-role --profile $AWS_PROFILE --role-name $ROLE_NAME --assume-role-policy-document file:///tmp/trust-policy.json > /dev/null
    echo "✓ Role created"
fi
aws iam put-role-policy --profile $AWS_PROFILE --role-name $ROLE_NAME --policy-name polaris-s3-access --policy-document file:///tmp/s3-policy.json
echo "✓ S3 policy attached to role"

# User
if ! aws iam get-user --profile $AWS_PROFILE --user-name $USER_NAME &>/dev/null; then
    aws iam create-user --profile $AWS_PROFILE --user-name $USER_NAME > /dev/null
    echo "✓ User created"
fi
aws iam put-user-policy --profile $AWS_PROFILE --user-name $USER_NAME --policy-name AssumeRolePolicy --policy-document file:///tmp/assume-role-policy.json
echo "✓ AssumeRole policy attached to user"

cat > /tmp/user-s3-policy.json << EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["s3:GetObject","s3:PutObject","s3:DeleteObject","s3:ListBucket","s3:GetBucketLocation"],
    "Resource": [
      "arn:aws:s3:::${S3_BUCKET}",
      "arn:aws:s3:::${S3_BUCKET}/*"
    ]
  }]
}
EOF
aws iam put-user-policy --profile $AWS_PROFILE --user-name $USER_NAME --policy-name S3Access --policy-document file:///tmp/user-s3-policy.json
echo "✓ S3 policy attached to user"

# Rotate access keys
for key in $(aws iam list-access-keys --profile $AWS_PROFILE --user-name $USER_NAME --query 'AccessKeyMetadata[*].AccessKeyId' --output text); do
    aws iam delete-access-key --profile $AWS_PROFILE --user-name $USER_NAME --access-key-id $key
done
OUTPUT=$(aws iam create-access-key --profile $AWS_PROFILE --user-name $USER_NAME)
KEY_ID=$(echo $OUTPUT | jq -r '.AccessKey.AccessKeyId')
SECRET=$(echo $OUTPUT | jq -r '.AccessKey.SecretAccessKey')

ROLE_ARN=$(aws iam get-role --profile $AWS_PROFILE --role-name $ROLE_NAME --query Role.Arn --output text)

echo ""
echo "✓ Done. Add to ops/.env:"
echo "  POLARIS_ROLE_ARN=$ROLE_ARN"
echo "  POLARIS_AWS_ACCESS_KEY_ID=$KEY_ID"
echo "  POLARIS_AWS_SECRET_ACCESS_KEY=$SECRET"

rm -f /tmp/s3-policy.json /tmp/trust-policy.json /tmp/assume-role-policy.json /tmp/user-s3-policy.json
