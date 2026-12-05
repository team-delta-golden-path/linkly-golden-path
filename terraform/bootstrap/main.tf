module "s3" {
  source             = "./modules/s3"
  state_bucket_names = var.state_bucket_names
}