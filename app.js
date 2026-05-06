// ⚠️ dotenv MUST be loaded FIRST — before any require that reads process.env
require('dotenv').config();

var createError = require('http-errors');
var express = require('express');
var path = require('path');
var cookieParser = require('cookie-parser');
var logger = require('morgan');
const http = require('http');

const { connectToMongoDB } = require('./config/db');
var indexRouter = require('./routes/index');
var usersRouter = require('./routes/users.routes');
var condidatRouter = require('./routes/candidat.routes');
var recruteurRouter = require('./routes/recruteur.routes');
var offreRouter = require('./routes/offre.routes');
var candidatureRouter = require('./routes/candidature.routes');
var matchingRouter = require('./routes/matching.routes');
var cvRouter = require('./routes/cv.routes');
var osRouter = require('./routes/os.routes');
var adminRoutes = require('./routes/admin.routes');

var app = express();
const cors = require('cors');
app.use(cors({ origin: 'http://localhost:3000', credentials: true }));

app.use(logger('dev'));
app.use(express.json());
app.use(express.urlencoded({ extended: false }));
app.use(cookieParser());
app.use(express.static(path.join(__dirname, 'public')));

app.use('/index', indexRouter);
app.use('/users', usersRouter);
app.use('/os', osRouter);
app.use('/candidats', condidatRouter); // Utiliser le routeur pour les candidats
app.use('/recruteurs', recruteurRouter); // Utiliser le routeur pour les recruteurs
app.use('/offres', offreRouter); // Utiliser le routeur pour les offres d'emploi
app.use('/candidatures', candidatureRouter); // Utiliser le routeur pour les candidatures
app.use('/cv', cvRouter); // Utiliser le routeur pour l'extraction de CV  
app.use('/matching', matchingRouter); // Utiliser le routeur pour le matching
app.use('/admin', adminRoutes); // Utiliser le routeur pour les fonctionnalités d'administration
// catch 404 and forward to error handler
app.use(function (req, res, next) {
  next(createError(404));
});

// error handler
app.use(function (err, req, res, next) {
  // set locals, only providing error in development
  res.locals.message = err.message;
  res.locals.error = req.app.get('env') === 'development' ? err : {};

  // render the error page
  res.status(err.status || 500);
  res.json({ error: true, message: err.message, status: err.status || 500 });
});

//2
const server = http.createServer(app);

connectToMongoDB(); // Connect to MongoDB before starting the server  
server.listen(process.env.PORT, () => {
  console.log(`Server is running on http://localhost:${process.env.PORT}`);
});
